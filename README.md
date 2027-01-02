# UK SIM Keep-Alive Kit — Chrome Extension, CLI & Bilingual Handbook (v1.0.0)

Independent, zero-tracking open utilities and bilingual technical documentation supporting overseas UK `+44` SIM holders — maintained by [getgiffgaff.com](https://getgiffgaff.com/).

## Included Deliverables

1. **`chrome-extension/`** — **UK SIM Keep-Alive & +44 Formatter (giffgaff Utility)** (Chrome Manifest V3)
   - Zero permissions, 100% offline/local popup utility.
   - Exact 5-month reminder & 6-calendar-month inactivity deadline calculator with month-end clamping and RFC 5545 `.ics` export.
   - Bidirectional UK `+44` / `07xxx` / `0044` / E.164 formatter + copyable `giffgaff.com` APN & USSD shortcodes (`*100#`, `43430`).
   - Verified China Mainland PAYG roaming cost estimator.
   - Packaged archive: `chrome-extension/dist/uk-sim-keep-alive-chrome-ext-v1.0.0.zip` (mirrored in `dist/`).
   - Store submission copy: `chrome-extension/CHROME_WEB_STORE_LISTING.md`.

2. **`clawhub-skill/`** — **OpenClaw / ClawHub Skill Package (`uk-giffgaff-sim-toolkit`)**
   - `SKILL.md` + `metadata.json` + stdlib-only Python CLI (`scripts/uk_sim_cli.py`).
   - Subcommands: `keep-alive`, `format-uk`, `roaming-cost`, `iccid-check` (ITU-T E.118 Luhn checksum validator).
   - Full unit test suite: `clawhub-skill/tests/test_uk_sim_cli.py`.

3. **`archive-handbook/`** — **2026 UK giffgaff SIM China Roaming & Keep-Alive Bilingual Handbook (PDF)**
   - Publication-grade EN/中文 reference manual (`archive-handbook/dist/2026-UK-giffgaff-SIM-China-Roaming-Keep-Alive-Handbook.pdf`, mirrored in `dist/`).
   - Covers the 6-calendar-month rule vs 180-day myth, verified China PAYG rates (as of 2026-12-28), and 3DS payment failure troubleshooting states.
   - Upload metadata (CC BY 4.0): `archive-handbook/ARCHIVE_ORG_METADATA.md`.

## Reference Documentation

- Canonical Site & Documentation Hub: https://getgiffgaff.com/
- English Browser Tools Hub: https://getgiffgaff.com/en/tools/?utm_source=dist_github
- Keep-Alive Reminder Web Tool (EN): https://getgiffgaff.com/en/tools/keep-number-reminder/?utm_source=dist_github
- China Roaming Rates Guide (EN): https://getgiffgaff.com/en/guides/giffgaff-china-roaming-rates/?utm_source=dist_github
- Usage & Keep-Alive Guide (ZH): https://getgiffgaff.com/guides/3-usage/
- 3DS Payment Troubleshooting Guide (ZH): https://getgiffgaff.com/guides/giffgaff-payment-3ds-failed-fix/?utm_source=dist_github

## Disclaimer

Independent third-party open utilities and reference documentation — not affiliated with, endorsed by, or sponsored by giffgaff Ltd. or Telefónica UK (O2).
