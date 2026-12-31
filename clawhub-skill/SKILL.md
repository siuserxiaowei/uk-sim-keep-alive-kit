---
name: uk-giffgaff-sim-toolkit
description: Calculate UK giffgaff SIM 6-month keep-alive deadlines (.ics), format +44 numbers, estimate China PAYG roaming costs, and validate SIM ICCIDs via Luhn.
version: 1.0.0
homepage: https://getgiffgaff.com/en/tools/
metadata:
  openclaw:
    requires:
      bins:
        - python3
    os:
      - macos
      - linux
      - windows
---

# UK giffgaff SIM Toolkit (`uk-giffgaff-sim-toolkit`)

Deterministic, zero-dependency Python stdlib toolkit for managing overseas UK `+44` SIM cards (giffgaff / O2 UK MVNO): exact 6-calendar-month inactivity deadline math, RFC 5545 `.ics` reminder generation, bidirectional UK `+44` phone formatting, verified China Mainland PAYG roaming estimation, and ITU-T E.118 SIM ICCID Luhn checksum verification.

## When to Use

Trigger this skill whenever a user asks to:
- Calculate when a UK giffgaff SIM expires due to inactivity, or generate a keep-alive `.ics` calendar reminder.
- Check whether receiving free SMS/OTP codes resets giffgaff's 6-month timer (it does **not**).
- Convert a UK phone number between `07xxx`, `+44 7xxx`, `0044 7xxx`, and `E.164`, or look up giffgaff APN / USSD balance codes (`giffgaff.com`, `*100#`, `43430`).
- Estimate Pay As You Go (PAYG) roaming charges in China Mainland.
- Validate a 19- or 20-digit telecom SIM `ICCID` (`894411...`) using the Luhn mod-10 algorithm.

## Bundled CLI (`scripts/uk_sim_cli.py`)

Run `python3 scripts/uk_sim_cli.py <subcommand>` from this skill's root directory. Pass `--json` on any subcommand for structured machine output.

### 1. `keep-alive` — 5-Month Checkpoint & 6-Calendar-Month Deadline

Calculates exact calendar-month clamping (e.g. `2026-01-31` + 5 months = `2026-06-30`; leap-year safe) rather than the inaccurate "180-day" approximation, flags non-qualifying actions, and optionally writes an RFC 5545 `.ics` file.

```bash
python3 scripts/uk_sim_cli.py keep-alive \
  --last-active 2026-01-31 \
  --action-type outgoing_sms \
  --label "Primary UK +44 SIM" \
  --ics-out ./keep-alive.ics \
  --json
```

Supported `--action-type` values:
- Qualifying (`resets_clock: true`): `outgoing_sms`, `call`, `data`, `topup`, `plan`
- Non-qualifying (`resets_clock: false`, emits warning): `incoming_sms_only`, `app_login`

### 2. `format-uk` — Bidirectional `+44` / `07xxx` / `0044` / E.164 Formatter & APN

Normalizes UK mobile formats, strips redundant trunk zeros (`+44 (0)7...`), detects non-mobile `070` / `076` allocations, and outputs official giffgaff APN and shortcodes.

```bash
python3 scripts/uk_sim_cli.py format-uk "+44 (0)7700 900123" --json
```

### 3. `roaming-cost` — Verified China Mainland PAYG Roaming Estimator

Computes exact Decimal GBP totals using verified PAYG rates (Incoming SMS: `£0.00`, Outgoing SMS: `£0.30/msg`, Voice calls make/receive: `£1.00/min`, Mobile data: `£0.20/MB`) and reminds the user that UK monthly plans (goodybags) do **not** cover China Mainland.

```bash
python3 scripts/uk_sim_cli.py roaming-cost \
  --incoming-sms 30 \
  --outgoing-sms 1 \
  --call-minutes 0 \
  --data-mb 0 \
  --credit-gbp 10.00 \
  --json
```

### 4. `iccid-check` — SIM ICCID Luhn Mod-10 & Issuer Validator

Validates 19–20 digit telecom ICCIDs (`89...`), identifies UK O2/giffgaff `894411` issuer prefixes, checks the Luhn checksum digit, and distinguishes 13-digit printed giffgaff SIM activation serials (SSN) from ICCIDs.

```bash
python3 scripts/uk_sim_cli.py iccid-check "8944110066000000015" --json
```

## Verified Domain Rules & References

- **6 Calendar Months ≠ 180 Days**: giffgaff T&Cs measure inactivity in calendar months. Always clamp month-end dates accurately and schedule a safety action at Month 5.
- **Receive-Only SMS Never Resets Inactivity**: Free incoming OTP texts do not generate a qualifying chargeable or top-up event. One outgoing SMS (`£0.30` from China Mainland) resets the 6-month timer.
- **Web Tools & Interactive Calculators**: [getgiffgaff.com UK SIM Tools](https://getgiffgaff.com/en/tools/)
- **Verified China PAYG Tariff & Roaming Reference**: [giffgaff China Roaming Rates Guide](https://getgiffgaff.com/en/guides/giffgaff-china-roaming-rates/)

*Disclaimer: Independent third-party open utility skill — not affiliated with, endorsed by, or sponsored by giffgaff Ltd. or Telefónica UK (O2).*
