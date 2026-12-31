#!/usr/bin/env python3
"""
Bidirectional Backlink Patrol Sentinel for getgiffgaff.com (Playbook Ch30 Sec 4.5).

Stdlib-only Python implementation:
- Normalized host primary key (lowercase, strip www., preserve multi-tenant subdomains).
- Deduplicates ledger entries by (site, normalized_host, source_url).
- Checks source URL HTTP status, X-Robots-Tag / <meta name="robots"> noindex,
  presence of <a> link to expected target host, and rel attributes
  (dofollow / nofollow / sponsored / ugc).
- Handles HTTP 403/429 and anti-bot challenges gracefully as MANUAL_CHECK_REQUIRED
  (never bypasses anti-bot or CAPTCHA gates).
- Checks target URL HTTP status & noindex on getgiffgaff.com (bidirectional check
  to catch 404/410 regressions immediately).
- Uses read-only `gh api` for GitHub PRs, Issues, and own repo metadata.
- Checks publishing API env vars (DEVTO_API_KEY, MEDIUM_TOKEN, HASHNODE_TOKEN)
  as SET/UNSET only (never prints secret values).
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
DEFAULT_HEADERS = {
    "User-Agent": DEFAULT_UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
}

ENV_KEYS = ("DEVTO_API_KEY", "MEDIUM_TOKEN", "HASHNODE_TOKEN")

GITHUB_PR_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/([^/]+)/([^/]+)/pull/(\d+)(?:[/?#].*)?$",
    re.IGNORECASE,
)
GITHUB_ISSUE_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/([^/]+)/([^/]+)/issues/(\d+)(?:[/?#].*)?$",
    re.IGNORECASE,
)
GITHUB_REPO_RE = re.compile(
    r"^https?://(?:www\.)?github\.com/([^/]+)/([^/?#]+?)(?:\.git)?(?:[/?#].*)?$",
    re.IGNORECASE,
)


def normalize_host(url_or_host: str) -> str:
    """Normalize host: lowercase, strip www., strip default ports, keep subdomains."""
    raw = (url_or_host or "").strip()
    if not raw:
        return ""
    if "://" not in raw and not raw.startswith("//"):
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    host = (parsed.netloc or "").lower().strip()
    if "@" in host:
        host = host.split("@", 1)[-1]
    if ":" in host:
        hostname, port = host.rsplit(":", 1)
        if port in ("80", "443") or port.isdigit():
            host = hostname
    if host.startswith("www."):
        host = host[4:]
    return host


def normalize_source_url(url: str) -> str:
    """Normalize URL string for deterministic deduplication."""
    raw = (url or "").strip()
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    scheme = (parsed.scheme or "https").lower()
    host = normalize_host(raw)
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{scheme}://{host}{path}{query}"


class LinkAndRobotsParser(HTMLParser):
    """Stdlib HTMLParser extracting <meta name='robots'>, canonical, and <a> links."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta_robots: list[str] = []
        self.canonical_url: str | None = None
        self.title: str = ""
        self._in_title = False
        self.links: list[dict[str, Any]] = []
        self._current_link: dict[str, Any] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs if k}

        if tag_l == "title":
            self._in_title = True
        elif tag_l == "meta":
            name = attr_map.get("name", "").strip().lower()
            http_equiv = attr_map.get("http-equiv", "").strip().lower()
            if name in ("robots", "googlebot") or http_equiv == "x-robots-tag":
                content = attr_map.get("content", "").strip()
                if content:
                    self.meta_robots.append(content)
        elif tag_l == "link":
            rels = [r.lower() for r in attr_map.get("rel", "").split()]
            if "canonical" in rels and attr_map.get("href"):
                self.canonical_url = attr_map["href"].strip()
        elif tag_l == "a":
            href = attr_map.get("href", "").strip()
            if href:
                rel_tokens = [
                    r.strip().lower()
                    for r in attr_map.get("rel", "").split()
                    if r.strip()
                ]
                self._current_link = {
                    "href": href,
                    "rel_tokens": rel_tokens,
                    "text_parts": [],
                }

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        if self._current_link is not None:
            self._current_link["text_parts"].append(data)

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l == "title":
            self._in_title = False
        elif tag_l == "a" and self._current_link is not None:
            text = " ".join("".join(self._current_link["text_parts"]).split())
            self.links.append(
                {
                    "href": self._current_link["href"],
                    "rel_tokens": self._current_link["rel_tokens"],
                    "anchor_text": text[:160],
                }
            )
            self._current_link = None


def build_opener() -> urllib.request.OpenerDirector:
    """Create opener respecting system/env HTTP/HTTPS proxies cleanly."""
    proxies = {
        k: v
        for k, v in urllib.request.getproxies().items()
        if k in ("http", "https") and v
    }
    if proxies:
        return urllib.request.build_opener(urllib.request.ProxyHandler(proxies))
    return urllib.request.build_opener()


OPENER = build_opener()


def fetch_http(
    url: str,
    method: str = "GET",
    timeout: int = 15,
    max_bytes: int = 1_500_000,
) -> dict[str, Any]:
    """Fetch HTTP response safely without bypassing anti-bot protections."""
    req = urllib.request.Request(url, headers=dict(DEFAULT_HEADERS), method=method)
    start = time.monotonic()
    try:
        with OPENER.open(req, timeout=timeout) as resp:
            elapsed_ms = int((time.monotonic() - start) * 1000)
            headers = {k.lower(): v for k, v in resp.headers.items()}
            body = ""
            if method != "HEAD":
                raw = resp.read(max_bytes)
                charset = resp.headers.get_content_charset() or "utf-8"
                body = raw.decode(charset, errors="replace")
            return {
                "ok": True,
                "status_code": resp.status,
                "final_url": resp.geturl(),
                "headers": headers,
                "body": body,
                "elapsed_ms": elapsed_ms,
                "error": None,
            }
    except urllib.error.HTTPError as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        headers = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
        body = ""
        try:
            if method != "HEAD" and exc.fp is not None:
                body = exc.fp.read(65_536).decode("utf-8", errors="replace")
        except Exception:
            body = ""
        return {
            "ok": False,
            "status_code": exc.code,
            "final_url": exc.geturl() or url,
            "headers": headers,
            "body": body,
            "elapsed_ms": elapsed_ms,
            "error": f"HTTPError:{exc.code}",
        }
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        return {
            "ok": False,
            "status_code": None,
            "final_url": url,
            "headers": {},
            "body": "",
            "elapsed_ms": elapsed_ms,
            "error": f"{type(exc).__name__}:{exc}",
        }


def is_antibot_challenge(http_res: dict[str, Any]) -> bool:
    """Detect HTTP 403/429 or explicit Cloudflare/bot challenge without bypassing."""
    code = http_res.get("status_code")
    if code in (403, 429):
        return True
    headers = http_res.get("headers") or {}
    if headers.get("cf-mitigated", "").lower() == "challenge":
        return True
    body_l = (http_res.get("body") or "")[:8192].lower()
    if code in (503, 401) and (
        "just a moment" in body_l or "cf-challenge" in body_l or "turnstile" in body_l
    ):
        return True
    return False


def classify_rel(rel_tokens: list[str]) -> str:
    """Classify link rel attribute into dofollow/nofollow/sponsored/ugc."""
    tokens = {t.lower() for t in rel_tokens}
    flags = []
    for flag in ("sponsored", "ugc", "nofollow"):
        if flag in tokens:
            flags.append(flag)
    if not flags:
        return "dofollow"
    return "+".join(flags)


def parse_html_signals(body: str, headers: dict[str, str], expected_target_url: str) -> dict[str, Any]:
    """Extract noindex, title, canonical, and links matching expected_target_url host."""
    parser = LinkAndRobotsParser()
    try:
        parser.feed(body)
        parser.close()
    except Exception:
        pass

    x_robots = (headers.get("x-robots-tag") or "").lower()
    meta_robots_joined = "; ".join(parser.meta_robots).lower()
    noindex_detected = ("noindex" in x_robots) or ("noindex" in meta_robots_joined)

    expected_host = normalize_host(expected_target_url)
    expected_path = urllib.parse.urlparse(expected_target_url).path.rstrip("/") or "/"

    matched_links: list[dict[str, Any]] = []
    for lnk in parser.links:
        href = lnk["href"]
        if href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        href_host = normalize_host(href)
        if expected_host and href_host == expected_host:
            rel_tokens = lnk["rel_tokens"]
            matched_links.append(
                {
                    "href": html.unescape(href),
                    "rel_attr": " ".join(rel_tokens),
                    "rel_classification": classify_rel(rel_tokens),
                    "anchor_text": lnk["anchor_text"],
                }
            )

    primary_match = None
    if matched_links:
        # Prefer link whose path matches expected_target_url path.
        for candidate in matched_links:
            cand_path = urllib.parse.urlparse(candidate["href"]).path.rstrip("/") or "/"
            if cand_path == expected_path:
                primary_match = candidate
                break
        if primary_match is None:
            primary_match = matched_links[0]

    return {
        "title": " ".join(parser.title.split())[:140],
        "canonical_url": parser.canonical_url,
        "x_robots_tag": headers.get("x-robots-tag", ""),
        "meta_robots": parser.meta_robots,
        "noindex_detected": noindex_detected,
        "link_found": len(matched_links) > 0,
        "matched_count": len(matched_links),
        "primary_match": primary_match,
        "matched_links": matched_links[:10],
    }


def run_gh_api(endpoint: str) -> dict[str, Any]:
    """Run read-only `gh api` subprocess, honoring system HTTPS proxy if needed."""
    env = os.environ.copy()
    env.setdefault("GH_PROMPT_DISABLED", "1")
    if "HTTPS_PROXY" not in env and "https_proxy" not in env:
        proxies = urllib.request.getproxies()
        https_proxy = proxies.get("https") or proxies.get("http")
        if https_proxy:
            env["HTTPS_PROXY"] = https_proxy
            env["HTTP_PROXY"] = https_proxy

    try:
        proc = subprocess.run(
            ["gh", "api", endpoint],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
            env=env,
        )
        if proc.returncode != 0:
            return {
                "ok": False,
                "error": (proc.stderr or proc.stdout or f"exit:{proc.returncode}").strip()[:300],
            }
        data = json.loads(proc.stdout)
        return {"ok": True, "data": data}
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}:{exc}"}


def inspect_github_entity(source_url: str) -> dict[str, Any] | None:
    """Inspect GitHub PR, Issue, or Repo via read-only `gh api`."""
    m_pr = GITHUB_PR_RE.match(source_url)
    if m_pr:
        owner, repo, num = m_pr.groups()
        res = run_gh_api(f"repos/{owner}/{repo}/pulls/{num}")
        if not res["ok"]:
            return {"kind": "pull_request", "ok": False, "error": res["error"]}
        d = res["data"]
        merged = bool(d.get("merged"))
        raw_state = (d.get("state") or "").lower()
        live_state = "merged" if merged else raw_state
        issue_comments = int(d.get("comments") or 0)
        review_comments = int(d.get("review_comments") or 0)
        return {
            "kind": "pull_request",
            "ok": True,
            "repo": f"{owner}/{repo}",
            "number": int(num),
            "state": live_state,
            "raw_state": raw_state,
            "merged": merged,
            "merged_at": d.get("merged_at"),
            "closed_at": d.get("closed_at"),
            "comments_count": issue_comments + review_comments,
            "issue_comments": issue_comments,
            "review_comments": review_comments,
            "title": d.get("title"),
        }

    m_issue = GITHUB_ISSUE_RE.match(source_url)
    if m_issue:
        owner, repo, num = m_issue.groups()
        res = run_gh_api(f"repos/{owner}/{repo}/issues/{num}")
        if not res["ok"]:
            return {"kind": "issue", "ok": False, "error": res["error"]}
        d = res["data"]
        return {
            "kind": "issue",
            "ok": True,
            "repo": f"{owner}/{repo}",
            "number": int(num),
            "state": (d.get("state") or "").lower(),
            "closed_at": d.get("closed_at"),
            "comments_count": int(d.get("comments") or 0),
            "title": d.get("title"),
        }

    m_repo = GITHUB_REPO_RE.match(source_url)
    if m_repo:
        owner, repo = m_repo.groups()
        res = run_gh_api(f"repos/{owner}/{repo}")
        if not res["ok"]:
            return {"kind": "repo", "ok": False, "error": res["error"]}
        d = res["data"]
        return {
            "kind": "repo",
            "ok": True,
            "repo": f"{owner}/{repo}",
            "private": bool(d.get("private")),
            "archived": bool(d.get("archived")),
            "homepage": d.get("homepage") or "",
            "stargazers_count": int(d.get("stargazers_count") or 0),
            "default_branch": d.get("default_branch") or "main",
        }

    return None


def check_target_url(target_url: str, cache: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Check target URL on getgiffgaff.com via GET (cached per run) for status + noindex."""
    norm_key = normalize_source_url(target_url)
    if norm_key in cache:
        return cache[norm_key]

    http_res = fetch_http(target_url, method="GET", timeout=15)
    signals = parse_html_signals(
        http_res.get("body") or "",
        http_res.get("headers") or {},
        target_url,
    )
    res = {
        "target_url": target_url,
        "target_http": http_res.get("status_code"),
        "final_url": http_res.get("final_url"),
        "elapsed_ms": http_res.get("elapsed_ms"),
        "noindex_detected": signals["noindex_detected"],
        "x_robots_tag": signals["x_robots_tag"],
        "meta_robots": signals["meta_robots"],
        "canonical_url": signals["canonical_url"],
        "title": signals["title"],
        "error": http_res.get("error"),
    }
    cache[norm_key] = res
    return res


def audit_entry(
    entry: dict[str, Any],
    target_cache: dict[str, dict[str, Any]],
    delay_sec: float,
) -> dict[str, Any]:
    """Perform bidirectional patrol audit on one ledger entry."""
    entry_id = entry["id"]
    entry_type = entry["entry_type"]
    source_url = entry["source_url"]
    expected_target_url = entry["expected_target_url"]
    notes_flag = entry.get("flag")

    out: dict[str, Any] = {
        "id": entry_id,
        "site": entry.get("site", "getgiffgaff.com"),
        "category": entry.get("category", entry_type),
        "entry_type": entry_type,
        "normalized_host": entry.get("normalized_host") or normalize_host(source_url),
        "source_url": source_url,
        "expected_target_url": expected_target_url,
        "flag": notes_flag,
        "source_http": None,
        "source_final_url": None,
        "target_http": None,
        "target_noindex": False,
        "noindex_detected": False,
        "link_found": False,
        "matched_href": None,
        "rel_attr": "",
        "rel_classification": None,
        "github": None,
        "status": "UNCHECKED",
        "severity": "WARN",
        "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }

    # 1. Target page baseline (getgiffgaff.com own URLs)
    if entry_type == "target_page":
        t_res = check_target_url(expected_target_url, target_cache)
        out["source_http"] = t_res["target_http"]
        out["source_final_url"] = t_res["final_url"]
        out["target_http"] = t_res["target_http"]
        out["target_noindex"] = t_res["noindex_detected"]
        out["noindex_detected"] = t_res["noindex_detected"]
        out["link_found"] = True
        out["matched_href"] = t_res["final_url"]
        out["title"] = t_res["title"]
        out["canonical_url"] = t_res["canonical_url"]

        code = t_res["target_http"]
        if code in (404, 410):
            out["status"] = f"TARGET_BROKEN_{code}"
            out["severity"] = "FAIL"
        elif code is None:
            out["status"] = f"TARGET_ERROR:{t_res.get('error')}"
            out["severity"] = "FAIL"
        elif code != 200:
            out["status"] = f"TARGET_HTTP_{code}"
            out["severity"] = "WARN" if code in (301, 302, 307, 308) else "FAIL"
        elif t_res["noindex_detected"]:
            out["status"] = "TARGET_NOINDEX"
            out["severity"] = "FAIL"
        else:
            out["status"] = "TARGET_LIVE_200"
            out["severity"] = "PASS"
        time.sleep(delay_sec)
        return out

    # 2. GitHub PR / Issue / Own Repo inspection via `gh api`
    gh_info = None
    if entry_type in ("github_pr", "github_issue", "github_repo"):
        gh_info = inspect_github_entity(source_url)
        out["github"] = gh_info

    # 3. Fetch source page HTML
    src_http = fetch_http(source_url, method="GET", timeout=15)
    out["source_http"] = src_http.get("status_code")
    out["source_final_url"] = src_http.get("final_url")

    signals = parse_html_signals(
        src_http.get("body") or "",
        src_http.get("headers") or {},
        expected_target_url,
    )
    out["noindex_detected"] = signals["noindex_detected"]
    out["link_found"] = signals["link_found"]
    if signals["primary_match"]:
        out["matched_href"] = signals["primary_match"]["href"]
        out["rel_attr"] = signals["primary_match"]["rel_attr"]
        out["rel_classification"] = signals["primary_match"]["rel_classification"]
        out["matched_links"] = signals["matched_links"]

    # 4. Bidirectional check on target URL on getgiffgaff.com
    check_tgt = out["matched_href"] or expected_target_url
    t_res = check_target_url(check_tgt, target_cache)
    out["target_http"] = t_res["target_http"]
    out["target_noindex"] = t_res["noindex_detected"]

    # Also verify expected_target_url explicitly if matched_href differed
    if check_tgt != expected_target_url:
        exp_res = check_target_url(expected_target_url, target_cache)
        if exp_res["target_http"] in (404, 410) and out["target_http"] == 200:
            out["expected_target_http"] = exp_res["target_http"]

    # 5. Classify bidirectional status
    t_code = out["target_http"]
    s_code = out["source_http"]

    if t_code in (404, 410):
        out["status"] = f"TARGET_BROKEN_{t_code}"
        out["severity"] = "FAIL"
    elif t_res["noindex_detected"]:
        out["status"] = "TARGET_NOINDEX"
        out["severity"] = "FAIL"
    elif entry_type in ("github_pr", "github_issue"):
        if gh_info and gh_info.get("ok"):
            state = gh_info.get("state")
            if state == "merged":
                out["status"] = "GITHUB_MERGED"
                out["severity"] = "PASS"
            elif state == "open":
                out["status"] = "GITHUB_OPEN"
                out["severity"] = "IN_FLIGHT"
            else:
                out["status"] = "GITHUB_CLOSED"
                out["severity"] = "WARN"
        elif is_antibot_challenge(src_http):
            out["status"] = "MANUAL_CHECK_REQUIRED"
            out["severity"] = "WARN"
        elif s_code == 200:
            out["status"] = "GITHUB_PAGE_200_API_ERR"
            out["severity"] = "WARN"
        else:
            out["status"] = f"SOURCE_HTTP_{s_code}" if s_code else f"ERROR:{src_http.get('error')}"
            out["severity"] = "FAIL"
    else:
        # External placement or Own GitHub Repo
        if is_antibot_challenge(src_http):
            out["status"] = "MANUAL_CHECK_REQUIRED"
            out["severity"] = "WARN"
        elif s_code is None:
            out["status"] = f"ERROR:{src_http.get('error')}"
            out["severity"] = "FAIL"
        elif s_code != 200:
            out["status"] = f"SOURCE_HTTP_{s_code}"
            out["severity"] = "FAIL"
        elif not out["link_found"]:
            out["status"] = "LINK_MISSING"
            out["severity"] = "WARN" if notes_flag == "NEEDS_CLAIM_FIX" else "FAIL"
        elif out["noindex_detected"]:
            out["status"] = "NOINDEX_BLACKHOLE"
            out["severity"] = "FAIL"
        elif out["rel_classification"] != "dofollow":
            out["status"] = "LIVE_NOFOLLOW"
            out["severity"] = "WARN" if notes_flag == "NEEDS_CLAIM_FIX" else "PASS"
        else:
            out["status"] = "LIVE_DOFOLLOW"
            out["severity"] = "WARN" if notes_flag == "NEEDS_CLAIM_FIX" else "PASS"

        # If NEEDS_CLAIM_FIX is explicitly flagged on an active page, surface clearly
        if notes_flag == "NEEDS_CLAIM_FIX" and out["status"].startswith("LIVE_"):
            out["status"] = f"{out['status']}_NEEDS_CLAIM_FIX"
            out["severity"] = "WARN"

    time.sleep(delay_sec)
    return out


def check_publishing_env() -> dict[str, str]:
    """Check whether publishing API keys are SET or UNSET without exposing values."""
    return {k: ("SET" if os.environ.get(k) else "UNSET") for k in ENV_KEYS}


def deduplicate_entries(entries: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Enforce zero duplicates by (site, normalized_host, source_url)."""
    seen: set[tuple[str, str, str]] = set()
    unique: list[dict[str, Any]] = []
    dups = 0
    for item in entries:
        site = normalize_host(item.get("site", "getgiffgaff.com"))
        norm_host = normalize_host(item.get("normalized_host") or item["source_url"])
        norm_src = normalize_source_url(item["source_url"])
        key = (site, norm_host, norm_src)
        if key in seen:
            dups += 1
            continue
        seen.add(key)
        item["normalized_host"] = norm_host
        unique.append(item)
    return unique, dups


def render_markdown_report(
    results: list[dict[str, Any]],
    summary: dict[str, Any],
    env_status: dict[str, str],
) -> str:
    """Render concise, evidence-grounded Day-0 Markdown report."""
    lines: list[str] = []
    lines.append("# Day-0 Baseline Backlink Patrol Report — `getgiffgaff.com`")
    lines.append("")
    lines.append(f"- **Run Timestamp (UTC)**: `{summary['checked_at']}`")
    lines.append(f"- **Total Audited Entries**: `{summary['total_entries']}` (Duplicates Removed: `{summary['duplicates_removed']}`)")
    lines.append(f"- **Unique Normalized Hosts**: `{summary['unique_hosts']}`")
    lines.append(
        f"- **Severity Breakdown**: PASS `{summary['counts_by_severity'].get('PASS', 0)}` · "
        f"IN_FLIGHT `{summary['counts_by_severity'].get('IN_FLIGHT', 0)}` · "
        f"WARN `{summary['counts_by_severity'].get('WARN', 0)}` · "
        f"FAIL `{summary['counts_by_severity'].get('FAIL', 0)}`"
    )
    lines.append("")

    lines.append("## 1. Publishing Cockpit API Key Check (Read-Only)")
    lines.append("")
    lines.append("| Env Var | Status |")
    lines.append("|---|---|")
    for k, v in env_status.items():
        lines.append(f"| `{k}` | `{v}` |")
    lines.append("")

    lines.append("## 2. Key Target URLs Health (`getgiffgaff.com`)")
    lines.append("")
    lines.append("| ID | Target URL | HTTP | Noindex | Canonical | Status |")
    lines.append("|---|---|---:|---|---|---|")
    for r in results:
        if r["entry_type"] == "target_page":
            lines.append(
                f"| `{r['id']}` | {r['expected_target_url']} | `{r['target_http']}` | "
                f"`{r['target_noindex']}` | `{r.get('canonical_url') or '-'}` | **{r['status']}** |"
            )
    lines.append("")

    lines.append("## 3. Own Public GitHub Assets (5)")
    lines.append("")
    lines.append("| ID | Repo | Src HTTP | Tgt HTTP | Link Found | Rel | GH Private/Archived | Status |")
    lines.append("|---|---|---:|---:|---|---|---|---|")
    for r in results:
        if r["entry_type"] == "github_repo":
            gh = r.get("github") or {}
            gh_meta = f"`{gh.get('private')}/{gh.get('archived')}`" if gh.get("ok") else "`API_ERR`"
            lines.append(
                f"| `{r['id']}` | {r['source_url']} | `{r['source_http']}` | `{r['target_http']}` | "
                f"`{r['link_found']}` | `{r.get('rel_classification') or '-'}` | {gh_meta} | **{r['status']}** |"
            )
    lines.append("")

    lines.append("## 4. GitHub PRs & Issues (5 New Today + 5 Existing)")
    lines.append("")
    lines.append("| ID | Category | PR/Issue | GH State | Comments | Tgt HTTP | Status |")
    lines.append("|---|---|---|---|---:|---:|---|")
    for r in results:
        if r["entry_type"] in ("github_pr", "github_issue"):
            gh = r.get("github") or {}
            st = gh.get("state") if gh.get("ok") else "api_err"
            cm = gh.get("comments_count") if gh.get("ok") else "-"
            lines.append(
                f"| `{r['id']}` | `{r['category']}` | {r['source_url']} | `{st}` | `{cm}` | "
                f"`{r['target_http']}` | **{r['status']}** |"
            )
    lines.append("")

    lines.append("## 5. Known Live External Placements (4)")
    lines.append("")
    lines.append("| ID | Host | Source URL | Src HTTP | Tgt HTTP | Noindex | Link Found | Rel | Status |")
    lines.append("|---|---|---|---:|---:|---|---|---|---|")
    for r in results:
        if r["entry_type"] == "external_placement":
            lines.append(
                f"| `{r['id']}` | `{r['normalized_host']}` | {r['source_url']} | "
                f"`{r['source_http']}` | `{r['target_http']}` | `{r['noindex_detected']}` | "
                f"`{r['link_found']}` | `{r.get('rel_classification') or '-'}` | **{r['status']}** |"
            )
    lines.append("")

    warns_fails = [r for r in results if r["severity"] in ("WARN", "FAIL")]
    lines.append("## 6. Alerts & Follow-up Items (WARN / FAIL)")
    lines.append("")
    if not warns_fails:
        lines.append("None — all entries passed.")
    else:
        for r in warns_fails:
            note = f" (flag={r['flag']})" if r.get("flag") else ""
            lines.append(f"- **[{r['severity']}] `{r['id']}`** (`{r['status']}`{note}): {r['source_url']} -> {r['expected_target_url']}")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Bidirectional Backlink Patrol Sentinel")
    parser.add_argument(
        "--ledger",
        default="backlink_ledger_20261231.json",
        help="Path to host-keyed JSON ledger",
    )
    parser.add_argument(
        "--json-out",
        default="day0_baseline_results.json",
        help="Path to output JSON results",
    )
    parser.add_argument(
        "--md-out",
        default="day0_baseline_report.md",
        help="Path to output Markdown report",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.3,
        help="Polite delay in seconds between source checks",
    )
    args = parser.parse_args()

    ledger_path = Path(args.ledger)
    with ledger_path.open("r", encoding="utf-8") as fh:
        ledger_data = json.load(fh)

    raw_entries = ledger_data.get("entries", [])
    entries, dups_removed = deduplicate_entries(raw_entries)

    target_cache: dict[str, dict[str, Any]] = {}
    results: list[dict[str, Any]] = []
    total = len(entries)
    for idx, item in enumerate(entries, start=1):
        print(f"[{idx}/{total}] Auditing {item['id']} ({item['source_url']})...", file=sys.stderr, flush=True)
        res = audit_entry(item, target_cache, delay_sec=args.delay)
        print(f"    -> {res['status']} ({res['severity']})", file=sys.stderr, flush=True)
        results.append(res)

    counts_by_severity: dict[str, int] = {}
    counts_by_status: dict[str, int] = {}
    for r in results:
        sev = r["severity"]
        st = r["status"]
        counts_by_severity[sev] = counts_by_severity.get(sev, 0) + 1
        counts_by_status[st] = counts_by_status.get(st, 0) + 1

    env_status = check_publishing_env()
    summary = {
        "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "ledger_path": str(ledger_path.resolve()),
        "total_entries": len(results),
        "duplicates_removed": dups_removed,
        "unique_hosts": len({r["normalized_host"] for r in results}),
        "counts_by_severity": counts_by_severity,
        "counts_by_status": counts_by_status,
        "publishing_env": env_status,
    }

    payload = {"summary": summary, "results": results}
    json_out = Path(args.json_out)
    json_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md_out = Path(args.md_out)
    md_out.write_text(render_markdown_report(results, summary, env_status), encoding="utf-8")

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
