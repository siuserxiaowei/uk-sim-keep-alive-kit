/**
 * Pure local logic for UK SIM Keep-Alive & +44 Formatter (giffgaff Utility).
 * Zero network calls, zero persistent storage, zero tracking.
 */

export const CHINA_ROAMING_RATES_PENCE = Object.freeze({
  incomingSms: 0,      // Free (£0.00)
  outgoingSms: 30,     // £0.30 per standard SMS
  callPerMinute: 100,  // £1.00 per minute (making or receiving)
  dataPerMb: 20        // £0.20 per MB (£204.80 / GB)
});

export const GIFFGAFF_APN = Object.freeze({
  apn: "giffgaff.com",
  username: "gg",
  password: "p",
  mmsc: "http://mmsc.mediamessaging.co.uk:8002",
  mmsProxy: "82.132.254.1:8080"
});

export const GIFFGAFF_SHORTCODES = Object.freeze([
  { code: "*100#", label: "Check PAYG Credit Balance (USSD)" },
  { code: "43430", label: "Top-Up Voucher & Balance Line" },
  { code: "443", label: "Voicemail Box (1616 On / 1626 Off)" }
]);

export const ACTION_TYPES = Object.freeze({
  outgoing_sms: {
    id: "outgoing_sms",
    label: "Sent 1 chargeable outgoing SMS (e.g. £0.30 roaming)",
    resetsClock: true
  },
  call_or_data: {
    id: "call_or_data",
    label: "Made a chargeable call or PAYG mobile data session",
    resetsClock: true
  },
  topup_or_plan: {
    id: "topup_or_plan",
    label: "Purchased PAYG credit top-up or plan (card/voucher)",
    resetsClock: true
  },
  incoming_sms_only: {
    id: "incoming_sms_only",
    label: "Received free incoming SMS / OTP codes ONLY",
    resetsClock: false
  },
  wifi_app_login: {
    id: "wifi_app_login",
    label: "Logged into giffgaff app/web on Wi-Fi without usage",
    resetsClock: false
  }
});

export function isLeapYear(year) {
  if (!Number.isInteger(year)) {
    throw new TypeError("Year must be an integer.");
  }
  return (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0;
}

export function daysInMonth(year, month) {
  if (!Number.isInteger(year) || !Number.isInteger(month) || month < 1 || month > 12) {
    throw new RangeError(`Invalid year/month: ${year}-${month}`);
  }
  if (month === 2) {
    return isLeapYear(year) ? 29 : 28;
  }
  if (month === 4 || month === 6 || month === 9 || month === 11) {
    return 30;
  }
  return 31;
}

export function parseIsoDate(isoDate) {
  if (typeof isoDate !== "string") {
    throw new TypeError("Date must be a YYYY-MM-DD string.");
  }
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate.trim());
  if (!match) {
    throw new RangeError(`Invalid ISO date format: "${isoDate}". Expected YYYY-MM-DD.`);
  }
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const maxDay = daysInMonth(year, month);
  if (day < 1 || day > maxDay) {
    throw new RangeError(`Invalid calendar date: "${isoDate}".`);
  }
  return { year, month, day };
}

export function formatIsoDate({ year, month, day }) {
  const y = String(year).padStart(4, "0");
  const m = String(month).padStart(2, "0");
  const d = String(day).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function formatIcsDate(isoDate) {
  const { year, month, day } = parseIsoDate(isoDate);
  return `${String(year).padStart(4, "0")}${String(month).padStart(2, "0")}${String(day).padStart(2, "0")}`;
}

/**
 * Adds exact calendar months with end-of-month clamping.
 * Example:
 *   2026-01-31 + 5 months -> 2026-06-30
 *   2026-01-31 + 6 months -> 2026-07-31
 *   2023-08-31 + 6 months -> 2024-02-29 (leap year)
 *   2025-08-31 + 6 months -> 2026-02-28 (non-leap year)
 */
export function addCalendarMonths(isoDate, monthsToAdd) {
  if (!Number.isInteger(monthsToAdd)) {
    throw new TypeError("monthsToAdd must be an integer.");
  }
  const { year, month, day } = parseIsoDate(isoDate);
  const totalMonths = year * 12 + (month - 1) + monthsToAdd;
  const targetYear = Math.floor(totalMonths / 12);
  const targetMonth = ((totalMonths % 12) + 12) % 12 + 1;
  const clampedDay = Math.min(day, daysInMonth(targetYear, targetMonth));
  return formatIsoDate({
    year: targetYear,
    month: targetMonth,
    day: clampedDay
  });
}

export function addCalendarDays(isoDate, daysToAdd) {
  if (!Number.isInteger(daysToAdd)) {
    throw new TypeError("daysToAdd must be an integer.");
  }
  const { year, month, day } = parseIsoDate(isoDate);
  const utcMs = Date.UTC(year, month - 1, day) + daysToAdd * 86400000;
  const d = new Date(utcMs);
  return formatIsoDate({
    year: d.getUTCFullYear(),
    month: d.getUTCMonth() + 1,
    day: d.getUTCDate()
  });
}

export function diffCalendarDays(startIso, endIso) {
  const s = parseIsoDate(startIso);
  const e = parseIsoDate(endIso);
  const startMs = Date.UTC(s.year, s.month - 1, s.day);
  const endMs = Date.UTC(e.year, e.month - 1, e.day);
  return Math.round((endMs - startMs) / 86400000);
}

export function getLocalTodayIso(now = new Date()) {
  return formatIsoDate({
    year: now.getFullYear(),
    month: now.getMonth() + 1,
    day: now.getDate()
  });
}

export function calculateKeepAliveSchedule({
  lastActiveDate,
  actionType = "outgoing_sms",
  todayDate = getLocalTodayIso()
}) {
  parseIsoDate(lastActiveDate);
  parseIsoDate(todayDate);

  const actionMeta = ACTION_TYPES[actionType];
  if (!actionMeta) {
    throw new RangeError(`Unsupported actionType: "${actionType}".`);
  }

  const reminder5MonthDate = addCalendarMonths(lastActiveDate, 5);
  const deadline6MonthDate = addCalendarMonths(lastActiveDate, 6);
  const myth180DayDate = addCalendarDays(lastActiveDate, 180);
  const totalSpanDays = diffCalendarDays(lastActiveDate, deadline6MonthDate);
  const mythDeltaDays = diffCalendarDays(myth180DayDate, deadline6MonthDate);
  const daysUntilReminder = diffCalendarDays(todayDate, reminder5MonthDate);
  const daysUntilDeadline = diffCalendarDays(todayDate, deadline6MonthDate);

  let status = "healthy";
  let warning = null;

  if (!actionMeta.resetsClock) {
    status = "action_invalid";
    warning =
      "Receiving free SMS/OTP codes or logging in over Wi-Fi does NOT reset giffgaff's 6-calendar-month inactivity clock. Enter your last chargeable SMS/call/data or top-up date, or send 1 chargeable SMS (£0.30 in China) today.";
  } else if (daysUntilDeadline < 0) {
    status = "expired";
    warning =
      "6-calendar-month window has passed. Check your giffgaff dashboard immediately to verify whether the SIM can still connect or requires urgent top-up.";
  } else if (daysUntilDeadline <= 14) {
    status = "urgent";
    warning =
      "Critical window: less than 15 days until the 6-calendar-month deactivation cutoff. Perform a qualifying chargeable action today.";
  } else if (daysUntilReminder <= 0) {
    status = "due_soon";
    warning =
      "5-month safety threshold reached. Send 1 outgoing SMS (£0.30 in China) or top up now to reset your 6-month timer comfortably ahead of deadline.";
  }

  return {
    lastActiveDate,
    todayDate,
    actionType,
    actionLabel: actionMeta.label,
    resetsClock: actionMeta.resetsClock,
    reminder5MonthDate,
    deadline6MonthDate,
    myth180DayDate,
    totalSpanDays,
    mythDeltaDays,
    daysUntilReminder,
    daysUntilDeadline,
    status,
    warning
  };
}

export function escapeIcsText(value) {
  return String(value ?? "")
    .replace(/\\/g, "\\\\")
    .replace(/;/g, "\\;")
    .replace(/,/g, "\\,")
    .replace(/\r?\n/g, "\\n");
}

/**
 * Folds a single ICS content line at <= 75 UTF-8 octets per RFC 5545 Section 3.1.
 */
export function foldIcsLine(line) {
  const encoder = new TextEncoder();
  if (encoder.encode(line).length <= 75) {
    return line;
  }
  const parts = [];
  let current = "";
  let currentBytes = 0;
  let limit = 75;

  for (const ch of line) {
    const chBytes = encoder.encode(ch).length;
    if (currentBytes + chBytes > limit) {
      parts.push(current);
      current = ch;
      currentBytes = chBytes;
      limit = 74; // Continuation line begins with a single ASCII space (1 byte)
    } else {
      current += ch;
      currentBytes += chBytes;
    }
  }
  if (current.length > 0) {
    parts.push(current);
  }
  return parts.join("\r\n ");
}

function formatUtcTimestamp(date = new Date()) {
  const pad = (n) => String(n).padStart(2, "0");
  return (
    `${date.getUTCFullYear()}` +
    `${pad(date.getUTCMonth() + 1)}` +
    `${pad(date.getUTCDate())}T` +
    `${pad(date.getUTCHours())}` +
    `${pad(date.getUTCMinutes())}` +
    `${pad(date.getUTCSeconds())}Z`
  );
}

export function generateKeepAliveIcs({
  lastActiveDate,
  actionType = "outgoing_sms",
  label = "UK +44 SIM",
  dtstamp = formatUtcTimestamp(),
  uidPrefix = null
}) {
  const schedule = calculateKeepAliveSchedule({ lastActiveDate, actionType });
  if (!schedule.resetsClock) {
    throw new Error(
      "Cannot generate keep-alive schedule from a non-qualifying action (incoming SMS / Wi-Fi login does not reset inactivity)."
    );
  }

  const cleanLabel = (label || "UK +44 SIM").trim().slice(0, 48) || "UK +44 SIM";
  const slug = cleanLabel.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "uk-sim";
  const baseUid = uidPrefix || `${slug}-${formatIcsDate(lastActiveDate)}`;

  const reminderStart = formatIcsDate(schedule.reminder5MonthDate);
  const reminderEnd = formatIcsDate(addCalendarDays(schedule.reminder5MonthDate, 1));
  const deadlineStart = formatIcsDate(schedule.deadline6MonthDate);
  const deadlineEnd = formatIcsDate(addCalendarDays(schedule.deadline6MonthDate, 1));

  const reminderDesc = escapeIcsText(
    `5-calendar-month keep-alive checkpoint for ${cleanLabel} (last qualifying activity: ${lastActiveDate}).\n` +
      `Action required before ${schedule.deadline6MonthDate}: send 1 chargeable outgoing SMS (£0.30 from China Mainland), make a chargeable call, or top up PAYG credit.\n` +
      `Note: Receiving free incoming SMS/OTP codes does NOT reset giffgaff's 6-month inactivity timer.\n` +
      `Reference tool: https://getgiffgaff.com/en/tools/keep-number-reminder/`
  );

  const deadlineDesc = escapeIcsText(
    `6-calendar-month hard inactivity cutoff for ${cleanLabel} (last qualifying activity: ${lastActiveDate}).\n` +
      `giffgaff T&Cs measure 6 calendar months (${schedule.totalSpanDays} days in this cycle), not 180 days.\n` +
      `Ensure at least 1 chargeable outgoing SMS, call, data session, or credit/plan purchase has completed before this date.\n` +
      `China PAYG roaming guide: https://getgiffgaff.com/en/guides/giffgaff-china-roaming-rates/`
  );

  const rawLines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//GetGiffgaff//UK SIM Keep-Alive Utility 1.0//EN",
    "CALSCALE:GREGORIAN",
    "METHOD:PUBLISH",
    `X-WR-CALNAME:${escapeIcsText(`${cleanLabel} Keep-Alive Schedule`)}`,
    "BEGIN:VEVENT",
    `UID:${baseUid}-5m-reminder@getgiffgaff.com`,
    `DTSTAMP:${dtstamp}`,
    `DTSTART;VALUE=DATE:${reminderStart}`,
    `DTEND;VALUE=DATE:${reminderEnd}`,
    `SUMMARY:${escapeIcsText(`[Keep-Alive 5M] ${cleanLabel} — Send 1 SMS (£0.30) or Top Up`)}`,
    `DESCRIPTION:${reminderDesc}`,
    "URL:https://getgiffgaff.com/en/tools/keep-number-reminder/",
    "STATUS:CONFIRMED",
    "TRANSP:TRANSPARENT",
    "BEGIN:VALARM",
    "ACTION:DISPLAY",
    "TRIGGER:PT9H",
    `DESCRIPTION:${escapeIcsText(`Keep-Alive Reminder: ${cleanLabel} reaches 5 calendar months today.`)}`,
    "END:VALARM",
    "END:VEVENT",
    "BEGIN:VEVENT",
    `UID:${baseUid}-6m-deadline@getgiffgaff.com`,
    `DTSTAMP:${dtstamp}`,
    `DTSTART;VALUE=DATE:${deadlineStart}`,
    `DTEND;VALUE=DATE:${deadlineEnd}`,
    `SUMMARY:${escapeIcsText(`[DEADLINE 6M] ${cleanLabel} — 6-Calendar-Month Cutoff`)}`,
    `DESCRIPTION:${deadlineDesc}`,
    "URL:https://getgiffgaff.com/en/guides/giffgaff-china-roaming-rates/",
    "STATUS:CONFIRMED",
    "TRANSP:TRANSPARENT",
    "BEGIN:VALARM",
    "ACTION:DISPLAY",
    "TRIGGER:-P7D",
    `DESCRIPTION:${escapeIcsText(`Urgent: 7 days left before ${cleanLabel} 6-calendar-month inactivity deadline.`)}`,
    "END:VALARM",
    "END:VEVENT",
    "END:VCALENDAR"
  ];

  return rawLines.map(foldIcsLine).join("\r\n") + "\r\n";
}

/**
 * Formats and validates UK mobile numbers across domestic 07xxx, +44 7xxx, 0044 7xxx, and E.164.
 */
export function formatUkMobile(rawInput) {
  if (typeof rawInput !== "string" || !rawInput.trim()) {
    return {
      valid: false,
      error: "Enter a UK mobile number starting with 07, +44 7, or 0044 7."
    };
  }

  const trimmed = rawInput.trim();
  if (/[^0-9+\s().-]/.test(trimmed)) {
    return {
      valid: false,
      error: "Contains invalid characters. Use digits, +, spaces, hyphens, or parentheses."
    };
  }

  // Detect common "+44 (0)7..." or "0044 (0)7..." redundant trunk zero
  let hadRedundantTrunkZero = false;
  let compact = trimmed.replace(/[\s().-]/g, "");

  if (compact.startsWith("+")) {
    if (!compact.startsWith("+44")) {
      return {
        valid: false,
        error: "Only UK (+44) numbers are supported."
      };
    }
    compact = compact.slice(3);
    if (compact.startsWith("0")) {
      hadRedundantTrunkZero = true;
      compact = compact.slice(1);
    }
  } else if (compact.startsWith("0044")) {
    compact = compact.slice(4);
    if (compact.startsWith("0")) {
      hadRedundantTrunkZero = true;
      compact = compact.slice(1);
    }
  } else if (compact.startsWith("44") && compact.length >= 12) {
    compact = compact.slice(2);
    if (compact.startsWith("0")) {
      hadRedundantTrunkZero = true;
      compact = compact.slice(1);
    }
  } else if (compact.startsWith("0")) {
    compact = compact.slice(1);
  }

  if (compact.includes("+")) {
    return {
      valid: false,
      error: "Misplaced '+' sign in phone number."
    };
  }

  if (!/^\d+$/.test(compact)) {
    return {
      valid: false,
      error: "Phone number must contain valid digits."
    };
  }

  if (!compact.startsWith("7")) {
    return {
      valid: false,
      error: "Not a UK 07 mobile range (UK mobiles start with 07 / +44 7)."
    };
  }

  if (compact.length !== 10) {
    return {
      valid: false,
      error: `Expected 10 digits after +44 (got ${compact.length}). Standard UK mobiles are 11 digits starting with 07.`
    };
  }

  const prefix2 = compact.slice(0, 2);
  const prefix4 = compact.slice(0, 4);
  let isStandardMobile = true;
  let rangeNote = "Valid UK mobile number range (Ofcom 07 mobile allocation).";

  if (prefix2 === "70") {
    isStandardMobile = false;
    rangeNote = "070 is a UK Personal Numbering range, not a standard giffgaff/UK mobile SIM.";
  } else if (prefix2 === "76" && prefix4 !== "7624") {
    isStandardMobile = false;
    rangeNote = "076 (except 07624 Isle of Man) is allocated to radiopaging, not standard mobile SIMs.";
  }

  const partA = compact.slice(0, 4); // 7xxx
  const partB = compact.slice(4);    // xxxxxx

  return {
    valid: true,
    isStandardMobile,
    hadRedundantTrunkZero,
    rangeNote,
    nationalSignificant: compact,
    e164: `+44${compact}`,
    international: `+44 ${partA} ${partB}`,
    idd0044: `0044 ${partA} ${partB}`,
    idd0044Compact: `0044${compact}`,
    ukNational: `0${partA} ${partB}`,
    ukNationalCompact: `0${compact}`
  };
}

function formatGbpFromPence(pence) {
  const sign = pence < 0 ? "-" : "";
  const abs = Math.abs(pence);
  return `${sign}£${(abs / 100).toFixed(2)}`;
}

/**
 * Estimates giffgaff China Mainland PAYG roaming cost using verified official rates:
 *   - Incoming SMS: Free (£0.00)
 *   - Outgoing SMS: £0.30 / SMS
 *   - Voice Calls (make or receive): £1.00 / min (billed per minute)
 *   - Mobile Data: £0.20 / MB
 *   - UK goodybags/plans do NOT cover China Mainland roaming.
 */
export function estimateChinaRoaming({
  incomingSms = 0,
  outgoingSms = 0,
  callMinutes = 0,
  dataMb = 0,
  currentCreditGbp = null
} = {}) {
  const inSms = Math.max(0, Math.floor(Number(incomingSms) || 0));
  const outSms = Math.max(0, Math.floor(Number(outgoingSms) || 0));
  const rawMinutes = Math.max(0, Number(callMinutes) || 0);
  const billedMinutes = Math.ceil(rawMinutes);
  const rawDataMb = Math.max(0, Number(dataMb) || 0);

  const incomingSmsPence = inSms * CHINA_ROAMING_RATES_PENCE.incomingSms;
  const outgoingSmsPence = outSms * CHINA_ROAMING_RATES_PENCE.outgoingSms;
  const callPence = billedMinutes * CHINA_ROAMING_RATES_PENCE.callPerMinute;
  const dataPence = Math.round(rawDataMb * CHINA_ROAMING_RATES_PENCE.dataPerMb);
  const totalPence = incomingSmsPence + outgoingSmsPence + callPence + dataPence;

  const warnings = [
    "UK monthly plans (goodybags) cover UK & eligible EU roaming only — China Mainland always bills from PAYG credit."
  ];

  if (rawDataMb > 0) {
    warnings.push(
      `Mobile data in China costs £0.20/MB (£204.80/GB). Keep Mobile Data Roaming OFF in phone settings to prevent background credit drain.`
    );
  }

  let remainingCreditPence = null;
  let remainingCreditFormatted = null;
  let sufficientCredit = null;
  let keepAliveCyclesFromCredit = null;

  if (currentCreditGbp !== null && currentCreditGbp !== "" && !Number.isNaN(Number(currentCreditGbp))) {
    const creditPence = Math.max(0, Math.round(Number(currentCreditGbp) * 100));
    remainingCreditPence = creditPence - totalPence;
    remainingCreditFormatted = formatGbpFromPence(remainingCreditPence);
    sufficientCredit = remainingCreditPence >= 0;
    keepAliveCyclesFromCredit = Math.floor(creditPence / CHINA_ROAMING_RATES_PENCE.outgoingSms);
  }

  return {
    goodybagCoversChina: false,
    inputs: {
      incomingSms: inSms,
      outgoingSms: outSms,
      callMinutes: rawMinutes,
      billedCallMinutes: billedMinutes,
      dataMb: rawDataMb
    },
    breakdownPence: {
      incomingSms: incomingSmsPence,
      outgoingSms: outgoingSmsPence,
      calls: callPence,
      data: dataPence,
      total: totalPence
    },
    breakdownFormatted: {
      incomingSms: formatGbpFromPence(incomingSmsPence),
      outgoingSms: formatGbpFromPence(outgoingSmsPence),
      calls: formatGbpFromPence(callPence),
      data: formatGbpFromPence(dataPence),
      total: formatGbpFromPence(totalPence)
    },
    remainingCreditPence,
    remainingCreditFormatted,
    sufficientCredit,
    keepAliveCyclesFromCredit,
    warnings
  };
}
