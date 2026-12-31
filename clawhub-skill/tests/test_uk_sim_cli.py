#!/usr/bin/env python3
"""Unit and CLI integration tests for scripts/uk_sim_cli.py."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
CLI_PATH = SCRIPTS_DIR / "uk_sim_cli.py"
sys.path.insert(0, str(SCRIPTS_DIR))

import uk_sim_cli  # noqa: E402


class TestUkSimCli(unittest.TestCase):
    def run_cli(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(CLI_PATH), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_keep_alive_month_clamping_and_leap_years(self) -> None:
        # Jan 31 + 5 months = Jun 30; Jan 31 + 6 months = Jul 31
        res = uk_sim_cli.calculate_keep_alive("2026-01-31", "outgoing_sms", today="2026-02-01")
        self.assertTrue(res["resets_clock"])
        self.assertEqual(res["reminder_5_month_date"], "2026-06-30")
        self.assertEqual(res["deadline_6_month_date"], "2026-07-31")
        self.assertEqual(res["total_span_days"], 181)

        # Leap year: 2023-08-31 + 6 months = 2024-02-29
        leap = uk_sim_cli.calculate_keep_alive("2023-08-31", "topup", today="2023-09-01")
        self.assertEqual(leap["deadline_6_month_date"], "2024-02-29")

        # Non-leap year: 2025-08-31 + 6 months = 2026-02-28
        non_leap = uk_sim_cli.calculate_keep_alive("2025-08-31", "topup", today="2025-09-01")
        self.assertEqual(non_leap["deadline_6_month_date"], "2026-02-28")

    def test_keep_alive_incoming_sms_does_not_reset_and_ics_export(self) -> None:
        warn_res = uk_sim_cli.calculate_keep_alive("2026-12-01", "incoming_sms_only", today="2026-12-28")
        self.assertFalse(warn_res["resets_clock"])
        self.assertEqual(warn_res["status"], "action_invalid")
        self.assertIn("does NOT reset", warn_res["warning"])

        with tempfile.TemporaryDirectory() as tmp:
            ics_file = Path(tmp) / "reminder.ics"
            proc = self.run_cli(
                "keep-alive",
                "--last-active",
                "2026-01-31",
                "--action-type",
                "outgoing_sms",
                "--label",
                "giffgaff Main SIM",
                "--ics-out",
                str(ics_file),
                "--json",
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["reminder_5_month_date"], "2026-06-30")
            raw_bytes = ics_file.read_bytes()
            self.assertIn(b"\r\n", raw_bytes)
            for physical_line in raw_bytes.split(b"\r\n"):
                self.assertLessEqual(len(physical_line), 75)
            unfolded = raw_bytes.decode("utf-8").replace("\r\n ", "")
            self.assertIn("DTSTART;VALUE=DATE:20260630", unfolded)
            self.assertIn("DTSTART;VALUE=DATE:20260731", unfolded)

    def test_format_uk_subcommand(self) -> None:
        for raw in ("07700 900123", "+44 7700 900123", "+44 (0)7700-900-123", "00447700900123"):
            proc = self.run_cli("format-uk", raw, "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertTrue(data["valid"])
            self.assertEqual(data["e164"], "+447700900123")
            self.assertEqual(data["international"], "+44 7700 900123")
            self.assertEqual(data["idd_0044"], "0044 7700 900123")
            self.assertEqual(data["uk_national"], "07700 900123")
            self.assertEqual(data["giffgaff_network"]["apn"], "giffgaff.com")

        # Invalid landline should return exit code 1
        bad = self.run_cli("format-uk", "020 7946 0958", "--json")
        self.assertEqual(bad.returncode, 1)

    def test_roaming_cost_subcommand(self) -> None:
        proc = self.run_cli(
            "roaming-cost",
            "--incoming-sms",
            "25",
            "--outgoing-sms",
            "2",
            "--call-minutes",
            "3",
            "--data-mb",
            "5.5",
            "--credit-gbp",
            "10",
            "--json",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertFalse(data["goodybag_covers_region"])
        self.assertEqual(data["breakdown_gbp"]["incoming_sms"], "£0.00")
        self.assertEqual(data["breakdown_gbp"]["outgoing_sms"], "£0.60")
        self.assertEqual(data["breakdown_gbp"]["calls"], "£3.00")
        self.assertEqual(data["breakdown_gbp"]["data"], "£1.10")
        self.assertEqual(data["breakdown_gbp"]["total"], "£4.70")
        self.assertEqual(data["remaining_credit_gbp"], "£5.30")
        self.assertEqual(data["keep_alive_sms_cycles_from_credit"], 33)

    def test_iccid_check_subcommand_luhn_and_uk_issuer(self) -> None:
        payload = "894411006600000001"
        check_digit = uk_sim_cli.compute_luhn_check_digit(payload)
        valid_iccid = f"{payload}{check_digit}"

        proc = self.run_cli("iccid-check", valid_iccid, "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["valid"])
        self.assertTrue(data["luhn_valid"])
        self.assertIn("giffgaff", data["issuer"])
        self.assertEqual(data["country"], "United Kingdom (+44)")

        # Tamper check digit -> exit code 2
        wrong_digit = (check_digit + 1) % 10
        bad_proc = self.run_cli("iccid-check", f"{payload}{wrong_digit}", "--json")
        self.assertEqual(bad_proc.returncode, 2)
        bad_data = json.loads(bad_proc.stdout)
        self.assertFalse(bad_data["valid"])
        self.assertEqual(bad_data["expected_check_digit"], check_digit)

        # 13-digit printed giffgaff activation SSN detection
        ssn_proc = self.run_cli("iccid-check", "1234567890123", "--json")
        self.assertEqual(ssn_proc.returncode, 2)
        ssn_data = json.loads(ssn_proc.stdout)
        self.assertTrue(ssn_data.get("is_giffgaff_activation_ssn"))


if __name__ == "__main__":
    unittest.main()
