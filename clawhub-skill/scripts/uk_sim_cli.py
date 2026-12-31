#!/usr/bin/env python3
"""
uk_sim_cli.py — Zero-dependency (Python stdlib-only) CLI for UK +44 / giffgaff SIM utilities.

Subcommands:
  1. keep-alive   Calculate exact 5-month reminder & 6-calendar-month inactivity deadline (+ optional RFC 5545 .ics)
  2. format-uk    Convert UK mobile numbers across 07xxx, +44 7xxx, 0044 7xxx, and E.164 (+ APN & USSD reference)
  3. roaming-cost Estimate China Mainland PAYG roaming cost using verified official rates
  4. iccid-check  Validate 19/20-digit telecom SIM ICCID via ITU-T E.118 & Luhn mod-10 checksum

References:
  - https://getgiffgaff.com/en/tools/
  - https://getgiffgaff.com/en/guides/giffgaff-china-roaming-rates/

Independent third-party utility — not affiliated with giffgaff Ltd.
"""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import json
import math
import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Dict, List, Optional

TOOLS_URL = "https://getgiffgaff.com/en/tools/"
ROAMING_GUIDE_URL = "https://getgiffgaff.com/en/guides/giffgaff-china-roaming-rates/"

QUALIFYING_ACTIONS = {
    "outgoing_sms": "Sent 1 chargeable outgoing SMS (e.g. £0.30 from China Mainland)",
    "call": "Made or received a chargeable voice call",
    "data": "Used chargeable PAYG mobile data",
    "topup": "Added PAYG credit top-up (card or voucher)",
    "plan": "Purchased a monthly plan (goodybag)",
}

NON_QUALIFYING_ACTIONS = {
    "incoming_sms_only": "Received free incoming SMS / OTP verification codes ONLY",
    "app_login": "Logged into giffgaff app or website over Wi-Fi without SIM usage",
}

ALL_ACTIONS = {**QUALIFYING_ACTIONS, **NON_QUALIFYING_ACTIONS}

CHINA_PAYG_RATES = {
    "incoming_sms_gbp": Decimal("0.00"),
    "outgoing_sms_gbp": Decimal("0.30"),
    "call_per_min_gbp": Decimal("1.00"),
    "data_per_mb_gbp": Decimal("0.20"),
}

GIFFGAFF_NETWORK_INFO = {
    "apn": "giffgaff.com",
    "apn_username": "gg",
    "apn_password": "p",
    "mmsc": "http://mmsc.mediamessaging.co.uk:8002",
    "ussd_balance": "*100#",
    "topup_shortcode": "43430",
    "voicemail": "443",
}


def parse_iso_date(value: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError(f"Invalid ISO date '{value}'. Expected YYYY-MM-DD.") from exc


def add_calendar_months(base_date: dt.date, months: int) -> dt.date:
    """Adds exact calendar months with month-end clamping (e.g., Jan 31 + 5m -> Jun 30)."""
    total_months = base_date.year * 12 + (base_date.month - 1) + months
    target_year = total_months // 12
    target_month = (total_months % 12) + 1
    max_day = calendar.monthrange(target_year, target_month)[1]
    return dt.date(target_year, target_month, min(base_date.day, max_day))


def escape_ics_text(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def fold_ics_line(line: str) -> str:
    """Folds a single RFC 5545 content line at <= 75 UTF-8 octets."""
    if len(line.encode("utf-8")) <= 75:
        return line
    parts: List[str] = []
    current = ""
    current_bytes = 0
    limit = 75
    for ch in line:
        ch_bytes = len(ch.encode("utf-8"))
        if current_bytes + ch_bytes > limit:
            parts.append(current)
            current = ch
            current_bytes = ch_bytes
            limit = 74  # Continuation line has 1 leading space byte
        else:
            current += ch
            current_bytes += ch_bytes
    if current:
        parts.append(current)
    return "\r\n ".join(parts)


def build_keep_alive_ics(
    schedule: Dict[str, Any],
    label: str = "UK +44 SIM",
    dtstamp: Optional[str] = None,
) -> str:
    if not schedule["resets_clock"]:
        raise ValueError(
            "Refusing to export keep-alive .ics for a non-qualifying action "
            "(incoming SMS / Wi-Fi login does not reset giffgaff inactivity)."
        )
    clean_label = (label or "UK +44 SIM").strip()[:48] or "UK +44 SIM"
    slug = re.sub(r"[^a-z0-9]+", "-", clean_label.lower()).strip("-") or "uk-sim"
    stamp = dtstamp or dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    rem_date = parse_iso_date(schedule["reminder_5_month_date"])
    dead_date = parse_iso_date(schedule["deadline_6_month_date"])
    last_active = schedule["last_active_date"]

    rem_start = rem_date.strftime("%Y%m%d")
    rem_end = (rem_date + dt.timedelta(days=1)).strftime("%Y%m%d")
    dead_start = dead_date.strftime("%Y%m%d")
    dead_end = (dead_date + dt.timedelta(days=1)).strftime("%Y%m%d")
    uid_base = f"{slug}-{last_active.replace('-', '')}"

    rem_desc = escape_ics_text(
        f"5-calendar-month keep-alive checkpoint for {clean_label} (last qualifying activity: {last_active}).\n"
        f"Send 1 chargeable outgoing SMS (£0.30 from China Mainland), make a chargeable call, or top up credit before {schedule['deadline_6_month_date']}.\n"
        f"Receiving free incoming OTP SMS does NOT reset inactivity.\n"
        f"Tools: {TOOLS_URL}"
    )
    dead_desc = escape_ics_text(
        f"6-calendar-month inactivity cutoff for {clean_label} ({schedule['total_span_days']} days, not 180 days).\n"
        f"Roaming rates & keep-alive reference: {ROAMING_GUIDE_URL}"
    )

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//GetGiffgaff//OpenClaw UK SIM Toolkit 1.0//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape_ics_text(clean_label + ' Keep-Alive')}",
        "BEGIN:VEVENT",
        f"UID:{uid_base}-5m@getgiffgaff.com",
        f"DTSTAMP:{stamp}",
        f"DTSTART;VALUE=DATE:{rem_start}",
        f"DTEND;VALUE=DATE:{rem_end}",
        f"SUMMARY:{escape_ics_text(f'[Keep-Alive 5M] {clean_label} — Send 1 SMS (£0.30) or Top Up')}",
        f"DESCRIPTION:{rem_desc}",
        f"URL:{TOOLS_URL}",
        "STATUS:CONFIRMED",
        "TRANSP:TRANSPARENT",
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        "TRIGGER:PT9H",
        f"DESCRIPTION:{escape_ics_text(f'5-month keep-alive reminder for {clean_label}')}",
        "END:VALARM",
        "END:VEVENT",
        "BEGIN:VEVENT",
        f"UID:{uid_base}-6m@getgiffgaff.com",
        f"DTSTAMP:{stamp}",
        f"DTSTART;VALUE=DATE:{dead_start}",
        f"DTEND;VALUE=DATE:{dead_end}",
        f"SUMMARY:{escape_ics_text(f'[DEADLINE 6M] {clean_label} — 6-Calendar-Month Cutoff')}",
        f"DESCRIPTION:{dead_desc}",
        f"URL:{ROAMING_GUIDE_URL}",
        "STATUS:CONFIRMED",
        "TRANSP:TRANSPARENT",
        "BEGIN:VALARM",
        "ACTION:DISPLAY",
        "TRIGGER:-P7D",
        f"DESCRIPTION:{escape_ics_text(f'7 days until 6-calendar-month cutoff for {clean_label}')}",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(fold_ics_line(line) for line in lines) + "\r\n"


def calculate_keep_alive(
    last_active: str,
    action_type: str = "outgoing_sms",
    today: Optional[str] = None,
) -> Dict[str, Any]:
    if action_type not in ALL_ACTIONS:
        raise ValueError(f"Unsupported action_type '{action_type}'. Choose from: {', '.join(ALL_ACTIONS)}")

    base = parse_iso_date(last_active)
    today_date = parse_iso_date(today) if today else dt.date.today()

    rem_5m = add_calendar_months(base, 5)
    dead_6m = add_calendar_months(base, 6)
    myth_180d = base + dt.timedelta(days=180)
    resets = action_type in QUALIFYING_ACTIONS

    days_until_rem = (rem_5m - today_date).days
    days_until_dead = (dead_6m - today_date).days

    warning: Optional[str] = None
    if not resets:
        status = "action_invalid"
        warning = (
            "WARNING: Receiving free incoming SMS/OTP codes or logging into the app over Wi-Fi "
            "does NOT reset giffgaff's 6-calendar-month inactivity timer. Use the date of your last "
            "chargeable SMS/call/data or credit/plan purchase, or send 1 outgoing SMS (£0.30 in China) today."
        )
    elif days_until_dead < 0:
        status = "expired"
        warning = "6-calendar-month deadline has elapsed. Check SIM status immediately."
    elif days_until_dead <= 14:
        status = "urgent"
        warning = "Urgent: <= 14 days before 6-calendar-month cutoff. Perform a qualifying chargeable action today."
    elif days_until_rem <= 0:
        status = "due_soon"
        warning = "5-month checkpoint reached. Send 1 outgoing SMS (£0.30 in China) or top up now."
    else:
        status = "healthy"

    return {
        "last_active_date": base.isoformat(),
        "today_date": today_date.isoformat(),
        "action_type": action_type,
        "action_description": ALL_ACTIONS[action_type],
        "resets_clock": resets,
        "reminder_5_month_date": rem_5m.isoformat(),
        "deadline_6_month_date": dead_6m.isoformat(),
        "myth_180_day_date": myth_180d.isoformat(),
        "total_span_days": (dead_6m - base).days,
        "myth_delta_days": (dead_6m - myth_180d).days,
        "days_until_reminder": days_until_rem,
        "days_until_deadline": days_until_dead,
        "status": status,
        "warning": warning,
        "references": {
            "tools": TOOLS_URL,
            "china_roaming_guide": ROAMING_GUIDE_URL,
        },
    }


def format_uk_number(raw: str) -> Dict[str, Any]:
    if not raw or not raw.strip():
        raise ValueError("Phone number cannot be empty.")

    trimmed = raw.strip()
    if re.search(r"[^0-9+\s().-]", trimmed):
        raise ValueError("Phone number contains unsupported characters.")

    compact = re.sub(r"[\s().-]", "", trimmed)
    had_redundant_trunk_zero = False

    if compact.startswith("+"):
        if not compact.startswith("+44"):
            raise ValueError("Only UK (+44) numbers are supported.")
        compact = compact[3:]
        if compact.startswith("0"):
            had_redundant_trunk_zero = True
            compact = compact[1:]
    elif compact.startswith("0044"):
        compact = compact[4:]
        if compact.startswith("0"):
            had_redundant_trunk_zero = True
            compact = compact[1:]
    elif compact.startswith("44") and len(compact) >= 12:
        compact = compact[2:]
        if compact.startswith("0"):
            had_redundant_trunk_zero = True
            compact = compact[1:]
    elif compact.startswith("0"):
        compact = compact[1:]

    if "+" in compact or not compact.isdigit():
        raise ValueError("Malformed phone digits.")

    if not compact.startswith("7"):
        raise ValueError("Not a UK 07 mobile number (must begin with 07 / +44 7 / 0044 7).")

    if len(compact) != 10:
        raise ValueError(f"Expected 10 national significant digits after +44 (got {len(compact)}).")

    prefix2 = compact[:2]
    prefix4 = compact[:4]
    is_standard_mobile = True
    range_note = "Standard Ofcom UK 07 mobile allocation."
    if prefix2 == "70":
        is_standard_mobile = False
        range_note = "070 is UK Personal Numbering, not a standard mobile SIM."
    elif prefix2 == "76" and prefix4 != "7624":
        is_standard_mobile = False
        range_note = "076 (except 07624 Isle of Man) is radiopaging, not a standard mobile SIM."

    part_a, part_b = compact[:4], compact[4:]
    return {
        "valid": True,
        "is_standard_mobile": is_standard_mobile,
        "had_redundant_trunk_zero": had_redundant_trunk_zero,
        "range_note": range_note,
        "e164": f"+44{compact}",
        "international": f"+44 {part_a} {part_b}",
        "idd_0044": f"0044 {part_a} {part_b}",
        "idd_0044_compact": f"0044{compact}",
        "uk_national": f"0{part_a} {part_b}",
        "uk_national_compact": f"0{compact}",
        "giffgaff_network": GIFFGAFF_NETWORK_INFO,
        "reference_url": TOOLS_URL,
    }


def _money(val: Decimal) -> str:
    q = val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if q < 0:
        return f"-£{abs(q):.2f}"
    return f"£{q:.2f}"


def calculate_roaming_cost(
    incoming_sms: int = 0,
    outgoing_sms: int = 0,
    call_minutes: float = 0.0,
    data_mb: float = 0.0,
    credit_gbp: Optional[float] = None,
) -> Dict[str, Any]:
    if incoming_sms < 0 or outgoing_sms < 0 or call_minutes < 0 or data_mb < 0:
        raise ValueError("Usage quantities cannot be negative.")

    billed_minutes = int(math.ceil(call_minutes))
    dec_data = Decimal(str(data_mb))

    in_cost = Decimal(incoming_sms) * CHINA_PAYG_RATES["incoming_sms_gbp"]
    out_cost = Decimal(outgoing_sms) * CHINA_PAYG_RATES["outgoing_sms_gbp"]
    call_cost = Decimal(billed_minutes) * CHINA_PAYG_RATES["call_per_min_gbp"]
    data_cost = (dec_data * CHINA_PAYG_RATES["data_per_mb_gbp"]).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    total_cost = in_cost + out_cost + call_cost + data_cost

    notes = [
        "UK monthly plans (goodybags) cover UK & eligible EU roaming only — China Mainland always bills from PAYG credit.",
        "Incoming SMS/OTP texts in China Mainland are £0.00 (Free).",
    ]
    if dec_data > 0:
        notes.append(
            "WARNING: Mobile data in China Mainland costs £0.20/MB (£204.80/GB). Keep Mobile Data Roaming OFF."
        )

    result: Dict[str, Any] = {
        "region": "China Mainland",
        "goodybag_covers_region": False,
        "rates_gbp": {k: f"{v:.2f}" for k, v in CHINA_PAYG_RATES.items()},
        "usage": {
            "incoming_sms": incoming_sms,
            "outgoing_sms": outgoing_sms,
            "call_minutes_input": call_minutes,
            "call_minutes_billed": billed_minutes,
            "data_mb": float(dec_data),
        },
        "breakdown_gbp": {
            "incoming_sms": _money(in_cost),
            "outgoing_sms": _money(out_cost),
            "calls": _money(call_cost),
            "data": _money(data_cost),
            "total": _money(total_cost),
        },
        "total_numeric_gbp": float(total_cost),
        "notes": notes,
        "reference_url": ROAMING_GUIDE_URL,
    }

    if credit_gbp is not None:
        if credit_gbp < 0:
            raise ValueError("credit_gbp cannot be negative.")
        dec_credit = Decimal(str(credit_gbp)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        remaining = dec_credit - total_cost
        cycles = int(dec_credit // CHINA_PAYG_RATES["outgoing_sms_gbp"])
        result["credit_gbp"] = _money(dec_credit)
        result["remaining_credit_gbp"] = _money(remaining)
        result["sufficient_credit"] = remaining >= 0
        result["keep_alive_sms_cycles_from_credit"] = cycles

    return result


def compute_luhn_check_digit(payload_digits: str) -> int:
    """Computes the ISO/IEC 7812-1 / ITU-T E.118 Luhn check digit for a numeric payload."""
    if not payload_digits.isdigit():
        raise ValueError("Luhn payload must contain digits only.")
    total = 0
    # Payload sits immediately to the left of the check digit, so rightmost payload digit is doubled
    for idx, ch in enumerate(reversed(payload_digits)):
        d = int(ch)
        if idx % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (10 - (total % 10)) % 10


def validate_iccid(raw_iccid: str) -> Dict[str, Any]:
    cleaned = re.sub(r"[\s-]", "", (raw_iccid or "").strip()).upper()
    if cleaned.endswith("F"):
        # GSM BCD padding nibble 'F' sometimes appears at index 20 when read via AT+CCID
        cleaned = cleaned[:-1]

    if not cleaned.isdigit():
        return {
            "valid": False,
            "input_cleaned": cleaned,
            "error": "ICCID must contain digits only (spaces/hyphens allowed).",
        }

    if len(cleaned) == 13:
        return {
            "valid": False,
            "input_cleaned": cleaned,
            "is_giffgaff_activation_ssn": True,
            "error": (
                "13 digits matches a giffgaff printed SIM Activation Serial (SSN), not an ITU-T E.118 ICCID. "
                "Full SIM ICCIDs are 19–20 digits starting with 894411... (check phone Settings -> About -> ICCID)."
            ),
        }

    if len(cleaned) not in (19, 20):
        return {
            "valid": False,
            "input_cleaned": cleaned,
            "length": len(cleaned),
            "error": f"Standard telecom SIM ICCIDs are 19 or 20 digits (got {len(cleaned)} digits).",
        }

    if not cleaned.startswith("89"):
        return {
            "valid": False,
            "input_cleaned": cleaned,
            "length": len(cleaned),
            "error": "Telecom SIM ICCIDs must begin with Major Industry Identifier '89' (ITU-T E.118).",
        }

    payload = cleaned[:-1]
    actual_check = int(cleaned[-1])
    expected_check = compute_luhn_check_digit(payload)
    luhn_ok = actual_check == expected_check

    country = "Unknown"
    issuer = "Telecom Carrier"
    if cleaned.startswith("8944"):
        country = "United Kingdom (+44)"
        if cleaned.startswith("894411"):
            issuer = "Telefónica UK (O2 / giffgaff MVNO)"
        elif cleaned.startswith("894410"):
            issuer = "Vodafone UK"
        elif cleaned.startswith("894430"):
            issuer = "EE (BT / Everything Everywhere UK)"
        elif cleaned.startswith("894420"):
            issuer = "Three UK (Hutchison 3G)"
    elif cleaned.startswith("8986"):
        country = "China Mainland (+86)"
    elif cleaned.startswith("89852"):
        country = "Hong Kong SAR (+852)"
    elif cleaned.startswith("891"):
        country = "North America (+1)"

    return {
        "valid": luhn_ok,
        "iccid": cleaned,
        "length": len(cleaned),
        "mii": "89 (Telecommunications)",
        "country": country,
        "issuer": issuer,
        "luhn_valid": luhn_ok,
        "actual_check_digit": actual_check,
        "expected_check_digit": expected_check,
        "error": None if luhn_ok else f"Luhn checksum mismatch: last digit is {actual_check}, expected {expected_check}.",
        "reference_url": TOOLS_URL,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="uk_sim_cli.py",
        description="UK +44 / giffgaff SIM Keep-Alive, Formatter, China Roaming & ICCID Utility (stdlib-only).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. keep-alive
    p_ka = sub.add_parser("keep-alive", help="Calculate 5-month reminder & 6-calendar-month inactivity deadline")
    p_ka.add_argument("--last-active", required=True, help="ISO date YYYY-MM-DD of last SIM activity")
    p_ka.add_argument(
        "--action-type",
        default="outgoing_sms",
        choices=list(ALL_ACTIONS.keys()),
        help="Activity type (incoming_sms_only warns that clock is NOT reset)",
    )
    p_ka.add_argument("--today", default=None, help="Optional reference today date YYYY-MM-DD")
    p_ka.add_argument("--label", default="UK +44 SIM", help="Calendar label for .ics export")
    p_ka.add_argument("--ics-out", default=None, help="Optional output path to write RFC 5545 .ics reminder")
    p_ka.add_argument("--json", action="store_true", help="Output structured JSON")

    # 2. format-uk
    p_fmt = sub.add_parser("format-uk", help="Normalize UK mobile numbers across 07xxx, +44, 0044, and E.164")
    p_fmt.add_argument("number", help="UK mobile number to normalize")
    p_fmt.add_argument("--json", action="store_true", help="Output structured JSON")

    # 3. roaming-cost
    p_roam = sub.add_parser("roaming-cost", help="Estimate China Mainland PAYG roaming costs")
    p_roam.add_argument("--incoming-sms", type=int, default=0, help="Number of incoming SMS (Free)")
    p_roam.add_argument("--outgoing-sms", type=int, default=1, help="Number of outgoing SMS (£0.30/msg)")
    p_roam.add_argument("--call-minutes", type=float, default=0.0, help="Call minutes made or received (£1.00/min)")
    p_roam.add_argument("--data-mb", type=float, default=0.0, help="Roaming mobile data in MB (£0.20/MB)")
    p_roam.add_argument("--credit-gbp", type=float, default=None, help="Optional current PAYG credit in GBP")
    p_roam.add_argument("--json", action="store_true", help="Output structured JSON")

    # 4. iccid-check
    p_iccid = sub.add_parser("iccid-check", help="Validate 19/20-digit SIM ICCID via Luhn checksum")
    p_iccid.add_argument("iccid", help="19- or 20-digit SIM ICCID (e.g. 894411...)")
    p_iccid.add_argument("--json", action="store_true", help="Output structured JSON")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "keep-alive":
            data = calculate_keep_alive(
                last_active=args.last_active,
                action_type=args.action_type,
                today=args.today,
            )
            if args.ics_out:
                ics_text = build_keep_alive_ics(data, label=args.label)
                out_path = Path(args.ics_out)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(ics_text.encode("utf-8"))
                data["ics_written_to"] = str(out_path)

            if args.json:
                print(json.dumps(data, indent=2, ensure_ascii=False))
            else:
                print(f"Last Activity : {data['last_active_date']} ({data['action_description']})")
                print(f"Resets Clock  : {'YES' if data['resets_clock'] else 'NO'}")
                if data["resets_clock"]:
                    print(f"5M Checkpoint : {data['reminder_5_month_date']} ({data['days_until_reminder']} days from {data['today_date']})")
                    print(f"6M Cutoff     : {data['deadline_6_month_date']} ({data['total_span_days']} days total; 180-day myth = {data['myth_180_day_date']})")
                if data["warning"]:
                    print(f"Notice        : {data['warning']}")
                if args.ics_out:
                    print(f"ICS Exported  : {data['ics_written_to']}")
                print(f"Reference     : {TOOLS_URL}")
            return 0

        if args.command == "format-uk":
            data = format_uk_number(args.number)
            if args.json:
                print(json.dumps(data, indent=2, ensure_ascii=False))
            else:
                print(f"E.164         : {data['e164']}")
                print(f"International : {data['international']}")
                print(f"IDD (0044)    : {data['idd_0044']}")
                print(f"UK Domestic   : {data['uk_national']}")
                print(f"Range Check   : {data['range_note']}")
                print(f"giffgaff APN  : {data['giffgaff_network']['apn']} (Balance: {data['giffgaff_network']['ussd_balance']}, Top-up: {data['giffgaff_network']['topup_shortcode']})")
            return 0

        if args.command == "roaming-cost":
            data = calculate_roaming_cost(
                incoming_sms=args.incoming_sms,
                outgoing_sms=args.outgoing_sms,
                call_minutes=args.call_minutes,
                data_mb=args.data_mb,
                credit_gbp=args.credit_gbp,
            )
            if args.json:
                print(json.dumps(data, indent=2, ensure_ascii=False))
            else:
                print(f"Region        : {data['region']} (Plans/Goodybags Cover Region: NO — PAYG Credit Only)")
                print(f"Incoming SMS  : {data['usage']['incoming_sms']} -> {data['breakdown_gbp']['incoming_sms']}")
                print(f"Outgoing SMS  : {data['usage']['outgoing_sms']} -> {data['breakdown_gbp']['outgoing_sms']}")
                print(f"Voice Calls   : {data['usage']['call_minutes_billed']} min -> {data['breakdown_gbp']['calls']}")
                print(f"Mobile Data   : {data['usage']['data_mb']} MB -> {data['breakdown_gbp']['data']}")
                print(f"Total Cost    : {data['breakdown_gbp']['total']}")
                if "remaining_credit_gbp" in data:
                    print(
                        f"PAYG Balance  : {data['remaining_credit_gbp']} remaining "
                        f"({data['keep_alive_sms_cycles_from_credit']} keep-alive SMS cycles in {data['credit_gbp']})"
                    )
                print(f"Tariff Guide  : {ROAMING_GUIDE_URL}")
            return 0

        if args.command == "iccid-check":
            data = validate_iccid(args.iccid)
            if args.json:
                print(json.dumps(data, indent=2, ensure_ascii=False))
            else:
                if data["valid"]:
                    print(f"ICCID Valid   : YES ({data['iccid']})")
                    print(f"Country       : {data['country']}")
                    print(f"Issuer        : {data['issuer']}")
                    print(f"Luhn Check    : PASS (check digit {data['actual_check_digit']})")
                else:
                    print(f"ICCID Valid   : NO")
                    print(f"Reason        : {data['error']}")
            return 0 if data["valid"] else 2

    except ValueError as exc:
        if getattr(args, "json", False):
            print(json.dumps({"valid": False, "error": str(exc)}, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
