import {
  calculateKeepAliveSchedule,
  estimateChinaRoaming,
  formatUkMobile,
  generateKeepAliveIcs,
  getLocalTodayIso
} from "./core.js";

function setupTabs() {
  const buttons = Array.from(document.querySelectorAll(".tab-btn"));
  const panels = {
    keepalive: document.getElementById("panel-keepalive"),
    formatter: document.getElementById("panel-formatter"),
    roaming: document.getElementById("panel-roaming")
  };

  buttons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      buttons.forEach((b) => {
        const isActive = b === btn;
        b.classList.toggle("active", isActive);
        b.setAttribute("aria-selected", String(isActive));
      });
      Object.entries(panels).forEach(([key, panel]) => {
        const show = key === target;
        panel.classList.toggle("active", show);
        panel.hidden = !show;
      });
    });
  });
}

function formatRelativeDays(days) {
  if (days === 0) return "Today";
  if (days === 1) return "In 1 day";
  if (days > 1) return `In ${days} days`;
  if (days === -1) return "1 day ago";
  return `${Math.abs(days)} days ago`;
}

function setupKeepAliveTab() {
  const dateInput = document.getElementById("last-active-date");
  const actionSelect = document.getElementById("action-type");
  const labelInput = document.getElementById("sim-label");
  const alertBox = document.getElementById("keepalive-alert");
  const out5mDate = document.getElementById("out-5m-date");
  const out5mRel = document.getElementById("out-5m-rel");
  const out6mDate = document.getElementById("out-6m-date");
  const out6mRel = document.getElementById("out-6m-rel");
  const outMyth = document.getElementById("out-myth-note");
  const exportBtn = document.getElementById("btn-export-ics");

  dateInput.value = getLocalTodayIso();

  function render() {
    const rawDate = dateInput.value;
    if (!rawDate) return;

    try {
      const schedule = calculateKeepAliveSchedule({
        lastActiveDate: rawDate,
        actionType: actionSelect.value
      });

      if (!schedule.resetsClock) {
        out5mDate.textContent = "Not Reset";
        out5mRel.textContent = "Clock still running";
        out6mDate.textContent = "Not Reset";
        out6mRel.textContent = "Enter chargeable date";
        outMyth.textContent =
          "Free incoming SMS/OTP codes do NOT extend your 6-calendar-month window.";
        exportBtn.disabled = true;
      } else {
        out5mDate.textContent = schedule.reminder5MonthDate;
        out5mRel.textContent = formatRelativeDays(schedule.daysUntilReminder);
        out6mDate.textContent = schedule.deadline6MonthDate;
        out6mRel.textContent = formatRelativeDays(schedule.daysUntilDeadline);

        const diffText =
          schedule.mythDeltaDays === 0
            ? "matches 180 days in this specific period"
            : `${Math.abs(schedule.mythDeltaDays)} day(s) ${
                schedule.mythDeltaDays > 0 ? "later" : "earlier"
              } than 180 days (${schedule.myth180DayDate})`;
        outMyth.textContent = `6 calendar months = ${schedule.totalSpanDays} days (${diffText}).`;
        exportBtn.disabled = false;
      }

      if (schedule.warning) {
        alertBox.textContent = schedule.warning;
        alertBox.classList.remove("hidden", "callout-warning", "callout-danger");
        alertBox.classList.add(
          !schedule.resetsClock || schedule.status === "expired" || schedule.status === "urgent"
            ? "callout-danger"
            : "callout-warning"
        );
      } else {
        alertBox.classList.add("hidden");
      }
    } catch (err) {
      alertBox.textContent = err.message;
      alertBox.classList.remove("hidden");
      exportBtn.disabled = true;
    }
  }

  exportBtn.addEventListener("click", () => {
    try {
      const icsContent = generateKeepAliveIcs({
        lastActiveDate: dateInput.value,
        actionType: actionSelect.value,
        label: labelInput.value || "UK +44 SIM"
      });
      const blob = new Blob([icsContent], { type: "text/calendar;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `uk-sim-keep-alive-${dateInput.value}.ics`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      alertBox.textContent = err.message;
      alertBox.classList.remove("hidden");
    }
  });

  dateInput.addEventListener("input", render);
  actionSelect.addEventListener("change", render);
  render();
}

function setupFormatterTab() {
  const input = document.getElementById("uk-number-input");
  const feedback = document.getElementById("formatter-feedback");
  const elE164 = document.getElementById("fmt-e164");
  const elIntl = document.getElementById("fmt-intl");
  const elIdd = document.getElementById("fmt-idd");
  const elUk = document.getElementById("fmt-uk");

  function render() {
    const raw = input.value.trim();
    if (!raw) {
      // Ofcom reserved drama/example range 07700 900123 as safe preview placeholder
      const sample = formatUkMobile("07700 900123");
      elE164.textContent = sample.e164;
      elIntl.textContent = sample.international;
      elIdd.textContent = sample.idd0044;
      elUk.textContent = sample.ukNational;
      feedback.textContent = "Showing Ofcom example number (07700 900123). Type above to convert locally.";
      feedback.className = "helper-text";
      return;
    }

    const res = formatUkMobile(raw);
    if (!res.valid) {
      feedback.textContent = res.error;
      feedback.className = "helper-text error";
      return;
    }

    elE164.textContent = res.e164;
    elIntl.textContent = res.international;
    elIdd.textContent = res.idd0044;
    elUk.textContent = res.ukNational;

    const notes = [];
    if (res.hadRedundantTrunkZero) {
      notes.push("Removed redundant trunk '0' after +44/0044.");
    }
    notes.push(res.rangeNote);
    feedback.textContent = notes.join(" ");
    feedback.className = res.isStandardMobile ? "helper-text" : "helper-text warn";
  }

  input.addEventListener("input", render);
  render();
}

function setupRoamingTab() {
  const inSmsEl = document.getElementById("roam-in-sms");
  const outSmsEl = document.getElementById("roam-out-sms");
  const callsEl = document.getElementById("roam-calls");
  const dataEl = document.getElementById("roam-data");
  const creditEl = document.getElementById("roam-credit");

  const totalEl = document.getElementById("roam-total");
  const creditBox = document.getElementById("roam-credit-box");
  const remainingEl = document.getElementById("roam-remaining");
  const brkInCount = document.getElementById("brk-in-count");
  const brkInCost = document.getElementById("brk-in-cost");
  const brkOutCount = document.getElementById("brk-out-count");
  const brkOutCost = document.getElementById("brk-out-cost");
  const brkCallMin = document.getElementById("brk-call-min");
  const brkCallCost = document.getElementById("brk-call-cost");
  const brkDataMb = document.getElementById("brk-data-mb");
  const brkDataCost = document.getElementById("brk-data-cost");
  const cyclesNote = document.getElementById("roam-cycles-note");

  function render() {
    const res = estimateChinaRoaming({
      incomingSms: inSmsEl.value,
      outgoingSms: outSmsEl.value,
      callMinutes: callsEl.value,
      dataMb: dataEl.value,
      currentCreditGbp: creditEl.value
    });

    totalEl.textContent = res.breakdownFormatted.total;
    brkInCount.textContent = String(res.inputs.incomingSms);
    brkInCost.textContent = res.breakdownFormatted.incomingSms;
    brkOutCount.textContent = String(res.inputs.outgoingSms);
    brkOutCost.textContent = res.breakdownFormatted.outgoingSms;
    brkCallMin.textContent = String(res.inputs.billedCallMinutes);
    brkCallCost.textContent = res.breakdownFormatted.calls;
    brkDataMb.textContent = String(res.inputs.dataMb);
    brkDataCost.textContent = res.breakdownFormatted.data;

    if (res.remainingCreditFormatted !== null) {
      creditBox.hidden = false;
      remainingEl.textContent = res.remainingCreditFormatted;
      remainingEl.classList.toggle("negative", !res.sufficientCredit);
      cyclesNote.textContent =
        res.inputs.dataMb > 0
          ? `Warning: £0.20/MB data drains credit rapidly. Turn Mobile Data Roaming OFF in China.`
          : `£${Number(creditEl.value).toFixed(2)} PAYG credit covers up to ${res.keepAliveCyclesFromCredit} keep-alive SMS cycles (1 SMS every 5–6 months).`;
      cyclesNote.className = res.inputs.dataMb > 0 ? "helper-text warn" : "helper-text";
    } else {
      creditBox.hidden = true;
      cyclesNote.textContent =
        "1 keep-alive outgoing SMS every 5–6 months costs £0.30 (~£0.60/year).";
      cyclesNote.className = "helper-text";
    }
  }

  [inSmsEl, outSmsEl, callsEl, dataEl, creditEl].forEach((el) => {
    el.addEventListener("input", render);
  });
  render();
}

function setupCopyButtons() {
  document.querySelectorAll(".copy-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const targetId = btn.dataset.copyTarget;
      const targetEl = document.getElementById(targetId);
      if (!targetEl) return;
      const text = targetEl.textContent.trim();
      try {
        await navigator.clipboard.writeText(text);
        const original = btn.textContent;
        btn.textContent = "Copied";
        btn.classList.add("copied");
        setTimeout(() => {
          btn.textContent = original;
          btn.classList.remove("copied");
        }, 1200);
      } catch {
        // Fallback selection if clipboard write is unavailable
        const range = document.createRange();
        range.selectNodeContents(targetEl);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
      }
    });
  });
}

document.addEventListener("DOMContentLoaded", () => {
  setupTabs();
  setupKeepAliveTab();
  setupFormatterTab();
  setupRoamingTab();
  setupCopyButtons();
});
