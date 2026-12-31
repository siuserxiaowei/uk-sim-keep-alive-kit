# Chrome Web Store Submission Package — UK SIM Keep-Alive & +44 Formatter (giffgaff Utility)

## 1. Store Listing Metadata

- **Extension Name (54 chars)**:
  `UK SIM Keep-Alive & +44 Formatter (giffgaff Utility)`
- **Short Description (127 chars — strictly <= 132 char CWS limit)**:
  `Calculate UK SIM 6-month inactivity deadlines (.ics), format +44 numbers & giffgaff APN, and estimate China PAYG roaming costs.`
- **Primary Category**: `Productivity` -> `Tools` (or `Workflow & Planning`)
- **Language**: `English (United Kingdom)` / `English`
- **Official Website / Homepage URL**:
  `https://getgiffgaff.com/en/tools/keep-number-reminder/`
- **Support URL**:
  `https://getgiffgaff.com/en/guides/giffgaff-china-roaming-rates/`
- **Upload Artifact**:
  `dist/uk-sim-keep-alive-chrome-ext-v1.0.0.zip`
- **Store Promotional Screenshots (`1280×800` 24-bit RGB PNG, no alpha)**:
  1. `chrome-extension/store-assets/cws-screenshot-1-keep-alive.png` (Tab 1: 6-Calendar-Month Keep-Alive & `.ics` Export)
  2. `chrome-extension/store-assets/cws-screenshot-2-uk-formatter.png` (Tab 2: UK `+44` Formatter & `giffgaff.com` APN)
  3. `chrome-extension/store-assets/cws-screenshot-3-china-roaming.png` (Tab 3: China Mainland PAYG Roaming Estimator)

---

## 2. Detailed Description (Ready to Paste)

Keep your overseas UK `+44` mobile number active without guesswork, spreadsheets, or privacy risk.

**UK SIM Keep-Alive & +44 Formatter (giffgaff Utility)** is a lightweight, 100% offline companion popup built for expats, international students, travellers, and dual-SIM users holding a UK giffgaff SIM outside the United Kingdom.

### Key Features

1. **Exact 6-Calendar-Month Keep-Alive Calculator & `.ics` Calendar Export**
   - Calculates both a **5-Month Safety Checkpoint** and the hard **6-Calendar-Month Inactivity Cutoff** using true calendar-month clamping (e.g. `Jan 31 + 5 months = Jun 30`, leap-year tested) rather than the inaccurate "180-day" rule of thumb.
   - Clearly distinguishes **qualifying chargeable actions** (sending 1 outgoing SMS, making a chargeable call/data connection, or topping up credit/plans) from **non-qualifying actions** (receiving free incoming SMS/OTP verification codes or logging into the web dashboard over Wi-Fi, which do **not** reset giffgaff's inactivity timer).
   - Exports a standard **RFC 5545 `.ics` calendar file** with built-in alarms directly to Apple Calendar, Google Calendar, or Outlook — generated locally in your browser.

2. **Instant UK `+44` Phone Number Formatter & Official APN Reference**
   - Converts UK mobile numbers across `E.164` (`+447...`), `International Spaced` (`+44 7...`), `IDD 0044` (`0044 7...`), and `UK Domestic` (`07...`).
   - Automatically strips redundant trunk zeros (such as `+44 (0)7...`) and flags non-mobile `070` / `076` ranges.
   - One-click copy for the official giffgaff data APN (`giffgaff.com`) and USSD balance/top-up shortcodes (`*100#`, `43430`).

3. **Transparent China Mainland PAYG Roaming Estimator**
   - Estimates real Pay As You Go costs in China Mainland using verified rates:
     - Incoming SMS / OTP texts: **Free (£0.00)**
     - Outgoing SMS: **£0.30 / text**
     - Voice calls (making or receiving): **£1.00 / minute**
     - Mobile data roaming: **£0.20 / MB** (£204.80 / GB)
   - Reminds users that UK monthly plans (goodybags) apply to the UK and eligible EU destinations only and do not cover China Mainland roaming.

### Privacy by Design (Zero Permissions)
- **Zero Chrome permissions requested** (`"permissions": []`, no host permissions, no background service worker).
- **Zero tracking or analytics**: No phone numbers, dates, or inputs are stored or transmitted anywhere. Everything runs 100% locally inside the extension popup and clears when closed.

### Full Web Tools & Documentation
- Online Keep-Alive Reminder Tool: https://getgiffgaff.com/en/tools/keep-number-reminder/
- giffgaff China Roaming Rates & Keep-Alive Guide: https://getgiffgaff.com/en/guides/giffgaff-china-roaming-rates/

### Disclaimer
Independent third-party utility — not affiliated with, endorsed by, or sponsored by giffgaff Ltd. or Telefónica UK (O2). Always verify live roaming tariffs and terms on official operator pages.

---

## 3. Chrome Web Store Privacy Practices Tab Answers

- **Single Purpose Description**:
  > Provides a 100% local popup utility to calculate UK giffgaff SIM 6-calendar-month inactivity deadlines (with `.ics` calendar export), format UK `+44` mobile numbers/APN settings, and estimate Pay As You Go roaming costs.

- **Permission Justifications**:
  - *Requested Permissions*: **None (`[]`)**
  - *Host Permissions*: **None**
  - *Remote Code*: **No — Does not use remote code. All HTML, CSS, and ES module JavaScript are bundled inside the extension package.**

- **Data Usage Certifications**:
  - Does this extension collect or transmit any user data? **No.**
  - Check all three CWS certifications confirming compliance with Developer Program Policies.

- **Suggested Tags / Search Keywords**:
  `uk sim`, `giffgaff`, `+44 formatter`, `sim keep alive`, `roaming calculator`, `ics reminder`, `e164 uk phone`
