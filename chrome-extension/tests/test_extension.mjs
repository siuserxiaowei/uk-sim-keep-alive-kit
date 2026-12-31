import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  addCalendarDays,
  addCalendarMonths,
  calculateKeepAliveSchedule,
  estimateChinaRoaming,
  formatUkMobile,
  generateKeepAliveIcs,
  isLeapYear,
  parseIsoDate
} from "../core.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const extRoot = path.resolve(__dirname, "..");

test("manifest.json adheres strictly to Chrome MV3 zero-permission policy", () => {
  const manifest = JSON.parse(fs.readFileSync(path.join(extRoot, "manifest.json"), "utf8"));
  assert.equal(manifest.manifest_version, 3);
  assert.equal(manifest.name, "UK SIM Keep-Alive & +44 Formatter (giffgaff Utility)");
  assert.ok(manifest.description.length <= 132, `Description length ${manifest.description.length} > 132`);
  assert.deepEqual(manifest.permissions, []);
  assert.equal(manifest.host_permissions, undefined);
  assert.equal(manifest.optional_permissions, undefined);
});

test("Calendar month-end clamping & leap years (6 calendar months != 180 days)", () => {
  // Jan 31 + 5 months = Jun 30 (clamped!), Jan 31 + 6 months = Jul 31 (31 days in July)
  assert.equal(addCalendarMonths("2026-01-31", 5), "2026-06-30");
  assert.equal(addCalendarMonths("2026-01-31", 6), "2026-07-31");

  // Leap year February clamping: Aug 31, 2023 + 6 months -> Feb 29, 2024
  assert.equal(isLeapYear(2024), true);
  assert.equal(addCalendarMonths("2023-08-31", 6), "2024-02-29");
  assert.equal(addCalendarMonths("2023-09-30", 5), "2024-02-29");

  // Non-leap year February clamping: Aug 31, 2025 + 6 months -> Feb 28, 2026
  assert.equal(isLeapYear(2026), false);
  assert.equal(addCalendarMonths("2025-08-31", 6), "2026-02-28");
  assert.equal(addCalendarMonths("2025-09-30", 5), "2026-02-28");

  // Century leap-year rules: 2000 leap, 1900 & 2100 not leap
  assert.equal(isLeapYear(2000), true);
  assert.equal(isLeapYear(1900), false);
  assert.equal(isLeapYear(2100), false);

  // Leap day Feb 29 + 6m & + 12m
  assert.equal(addCalendarMonths("2024-02-29", 6), "2024-08-29");
  assert.equal(addCalendarMonths("2024-02-29", 12), "2025-02-28");

  // Mar 31 + 6 months -> Sep 30 (183 days, NOT 180 days!)
  const sched = calculateKeepAliveSchedule({
    lastActiveDate: "2026-03-31",
    actionType: "outgoing_sms",
    todayDate: "2026-04-01"
  });
  assert.equal(sched.reminder5MonthDate, "2026-08-31");
  assert.equal(sched.deadline6MonthDate, "2026-09-30");
  assert.equal(sched.totalSpanDays, 183);
  assert.notEqual(sched.deadline6MonthDate, addCalendarDays("2026-03-31", 180));

  // Reject impossible dates
  assert.throws(() => parseIsoDate("2025-02-29"), RangeError);
  assert.throws(() => parseIsoDate("2026-04-31"), RangeError);
});

test("Distinguishes chargeable reset actions vs receive-only SMS warning", () => {
  const incomingOnly = calculateKeepAliveSchedule({
    lastActiveDate: "2026-12-01",
    actionType: "incoming_sms_only",
    todayDate: "2026-12-28"
  });
  assert.equal(incomingOnly.resetsClock, false);
  assert.equal(incomingOnly.status, "action_invalid");
  assert.match(incomingOnly.warning, /does NOT reset/i);

  // Refuses to export misleading keep-alive .ics for non-qualifying receive-only SMS
  assert.throws(
    () =>
      generateKeepAliveIcs({
        lastActiveDate: "2026-12-01",
        actionType: "incoming_sms_only"
      }),
    /non-qualifying action/i
  );

  const outgoingSms = calculateKeepAliveSchedule({
    lastActiveDate: "2026-12-01",
    actionType: "outgoing_sms",
    todayDate: "2026-12-28"
  });
  assert.equal(outgoingSms.resetsClock, true);
  assert.equal(outgoingSms.reminder5MonthDate, "2027-05-01");
  assert.equal(outgoingSms.deadline6MonthDate, "2027-06-01");
});

test("Exports valid RFC 5545 .ics calendar file with CRLF and <=75-octet folded lines", () => {
  const ics = generateKeepAliveIcs({
    lastActiveDate: "2026-01-31",
    actionType: "outgoing_sms",
    label: "Primary giffgaff +44 SIM",
    dtstamp: "20261228T120000Z"
  });

  // Must use CRLF line endings
  assert.ok(ics.includes("\r\n"), "Expected CRLF line endings");
  const lines = ics.split("\r\n");
  assert.equal(lines[0], "BEGIN:VCALENDAR");
  assert.equal(lines[lines.length - 2], "END:VCALENDAR");
  assert.equal(lines[lines.length - 1], "");

  // Every physical line must be <= 75 UTF-8 octets per RFC 5545 §3.1
  const encoder = new TextEncoder();
  for (const line of lines) {
    assert.ok(
      encoder.encode(line).length <= 75,
      `Line exceeds 75 octets (${encoder.encode(line).length}): ${line}`
    );
  }

  // Unfold lines and verify exact dates (Jan 31 -> Jun 30 reminder & Jul 31 deadline)
  const unfolded = ics.replace(/\r\n /g, "");
  assert.ok(unfolded.includes("VERSION:2.0"));
  assert.ok(unfolded.includes("DTSTART;VALUE=DATE:20260630"));
  assert.ok(unfolded.includes("DTEND;VALUE=DATE:20260701"));
  assert.ok(unfolded.includes("DTSTART;VALUE=DATE:20260731"));
  assert.ok(unfolded.includes("DTEND;VALUE=DATE:20260801"));
  assert.equal((unfolded.match(/BEGIN:VEVENT/g) || []).length, 2);
  assert.equal((unfolded.match(/BEGIN:VALARM/g) || []).length, 2);
});

test("+44 UK Mobile Formatter handles 07xxx, +44 7xxx, +44 (0)7xxx, 0044 7xxx, and invalid inputs", () => {
  const expected = "+447700900123";

  for (const variant of [
    "07700 900123",
    "07700-900-123",
    "+44 7700 900123",
    "+447700900123",
    "0044 7700 900123",
    "00447700900123",
    "447700900123",
    "7700900123"
  ]) {
    const res = formatUkMobile(variant);
    assert.equal(res.valid, true, `Failed on variant: ${variant}`);
    assert.equal(res.isStandardMobile, true);
    assert.equal(res.e164, expected);
    assert.equal(res.international, "+44 7700 900123");
    assert.equal(res.idd0044, "0044 7700 900123");
    assert.equal(res.ukNational, "07700 900123");
  }

  // Redundant trunk zero "+44 (0)7700 900123"
  const trunkZero = formatUkMobile("+44 (0)7700 900123");
  assert.equal(trunkZero.valid, true);
  assert.equal(trunkZero.hadRedundantTrunkZero, true);
  assert.equal(trunkZero.e164, expected);

  // Non-standard 070 personal numbering flagged accurately
  const personalRange = formatUkMobile("07012 345678");
  assert.equal(personalRange.valid, true);
  assert.equal(personalRange.isStandardMobile, false);

  // Landline 020 rejected as non-mobile
  assert.equal(formatUkMobile("020 7946 0958").valid, false);
  // Non-UK +1 rejected
  assert.equal(formatUkMobile("+1 415 555 2671").valid, false);
  // Wrong length rejected
  assert.equal(formatUkMobile("07700 90012").valid, false);
});

test("China Mainland PAYG Roaming Estimator computes exact pence math", () => {
  // 50 incoming OTP texts + 1 keep-alive outgoing text = £0.30
  const keepAliveOnly = estimateChinaRoaming({
    incomingSms: 50,
    outgoingSms: 1,
    callMinutes: 0,
    dataMb: 0,
    currentCreditGbp: 10
  });
  assert.equal(keepAliveOnly.goodybagCoversChina, false);
  assert.equal(keepAliveOnly.breakdownFormatted.incomingSms, "£0.00");
  assert.equal(keepAliveOnly.breakdownFormatted.outgoingSms, "£0.30");
  assert.equal(keepAliveOnly.breakdownFormatted.total, "£0.30");
  assert.equal(keepAliveOnly.remainingCreditFormatted, "£9.70");
  assert.equal(keepAliveOnly.keepAliveCyclesFromCredit, 33);

  // Mixed usage: 2 outgoing SMS (£0.60) + 3 min calls (£3.00) + 5.5 MB data (£1.10) = £4.70
  const mixed = estimateChinaRoaming({
    incomingSms: 12,
    outgoingSms: 2,
    callMinutes: 3,
    dataMb: 5.5,
    currentCreditGbp: 4.0
  });
  assert.equal(mixed.breakdownPence.total, 470);
  assert.equal(mixed.breakdownFormatted.total, "£4.70");
  assert.equal(mixed.sufficientCredit, false);
  assert.equal(mixed.remainingCreditFormatted, "-£0.70");
  assert.ok(mixed.warnings.some((w) => w.includes("£0.20/MB")));
});
