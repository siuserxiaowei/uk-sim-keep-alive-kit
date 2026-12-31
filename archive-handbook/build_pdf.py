#!/usr/bin/env python3
"""
Builds dist/2026-UK-giffgaff-SIM-China-Roaming-Keep-Alive-Handbook.pdf
from src/handbook.html using headless Google Chrome for crisp vector CJK+EN typography
and preserves real clickable PDF URI annotations.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

CHROME_BIN = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
HTML_SRC = HERE / "src" / "handbook.html"
PDF_NAME = "2026-UK-giffgaff-SIM-China-Roaming-Keep-Alive-Handbook.pdf"
LOCAL_DIST_PDF = HERE / "dist" / PDF_NAME
ROOT_DIST_PDF = REPO_ROOT / "dist" / PDF_NAME

REQUIRED_URLS = [
    "https://getgiffgaff.com/en/guides/giffgaff-china-roaming-rates/",
    "https://getgiffgaff.com/en/tools/keep-number-reminder/",
    "https://getgiffgaff.com/guides/3-usage/",
    "https://getgiffgaff.com/guides/giffgaff-payment-3ds-failed-fix/",
]


def main() -> int:
    if not CHROME_BIN.exists():
        print(f"ERROR: Google Chrome not found at {CHROME_BIN}", file=sys.stderr)
        return 1
    if not HTML_SRC.exists():
        print(f"ERROR: Source HTML not found at {HTML_SRC}", file=sys.stderr)
        return 1

    LOCAL_DIST_PDF.parent.mkdir(parents=True, exist_ok=True)
    ROOT_DIST_PDF.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        str(CHROME_BIN),
        "--headless",
        "--disable-gpu",
        "--no-pdf-header-footer",
        "--print-to-pdf-no-header",
        f"--print-to-pdf={LOCAL_DIST_PDF}",
        HTML_SRC.as_uri(),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not LOCAL_DIST_PDF.exists():
        print(f"Chrome PDF generation failed ({proc.returncode}): {proc.stderr}", file=sys.stderr)
        return 1

    # Verify embedded clickable URI links inside PDF object stream
    raw_pdf = LOCAL_DIST_PDF.read_bytes()
    found_uris = set(re.findall(rb"/URI\s*\((https://[^)]+)\)", raw_pdf))
    decoded_uris = {u.decode("utf-8", errors="ignore") for u in found_uris}

    missing = [u for u in REQUIRED_URLS if u not in decoded_uris]
    if missing:
        print(f"ERROR: Missing clickable PDF /URI annotations for: {missing}", file=sys.stderr)
        return 2

    shutil.copy2(LOCAL_DIST_PDF, ROOT_DIST_PDF)

    size_kb = LOCAL_DIST_PDF.stat().st_size / 1024.0
    print(f"Built PDF: {LOCAL_DIST_PDF} ({size_kb:.1f} KB)")
    print(f"Mirrored : {ROOT_DIST_PDF}")
    print(f"Verified {len(REQUIRED_URLS)} required clickable /URI annotations in PDF.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
