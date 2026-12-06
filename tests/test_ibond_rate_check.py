import json
from pathlib import Path
import subprocess
import sys
import unittest


COUNTS = "counts: semiannual-rate=0 cpi-missing=0 composite-rate=0 fixed-negative=0 bad-period-start=0 wrong-announcement=0 redeem-too-early=0 valued-as-of=0 redeem-no-penalty=0 purchase-minimum=0 purchase-limit=0 paper-ended=0"


def rate(fixed="1.40", inflation="2.04", composite="5.51", date="2026-11-01"):
    return {"set": date, "fixed": fixed, "inflation": inflation, "composite": composite}


def bond(**kwargs):
    result = {"id": "b1", "owner": "o1", "channel": "electronic", "issue": "2026-03-01", "amount": "2500.00"}
    result.update(kwargs)
    return result


class CheckerTests(unittest.TestCase):
    def run_cli(self, data=None, args=("-",), raw=None):
        return subprocess.run([sys.executable, "-B", "-m", "ibond_rate_check", *args], input=raw if raw is not None else json.dumps(data), text=True, capture_output=True)

    def verdict(self, data, code=0, contains=None):
        result = self.run_cli(data)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        if contains is not None:
            self.assertIn(contains, result.stdout)
        return result.stdout

    def test_clean_full_file_and_stdin(self):
        expected = f"summary: errors=0 warnings=0 notes=0\n{COUNTS}\nskipped: none\n"
        path = Path("samples/clean-full.json")
        result = self.run_cli(args=(str(path),))
        self.assertEqual((result.returncode, result.stdout), (0, expected))
        result = self.run_cli(raw=path.read_text())
        self.assertEqual((result.returncode, result.stdout), (0, expected))

    def test_empty_object_skips_all_groups(self):
        self.verdict({}, contains="skipped: semiannual-rate, composite-rate, rate-period, redeem-and-limits")

    def test_semiannual_rate_may_set_and_mismatch(self):
        data = {"cpi": [{"month": "2025-09", "value": "300"}, {"month": "2026-03", "value": "306"}], "rates": [rate("0.00", "2.00", "4.00", "2026-05-01")]}
        self.verdict(data)
        data["rates"][0] = rate("0.00", "1.00", "2.00", "2026-05-01")
        self.verdict(data, 1, "semiannual-rate error")
        data["rates"][0] = rate("0.00", "1.٢٣", "2.46", "2026-05-01")
        self.verdict(data, 1, "published inflation 1.23% != expected 2.00%")

    def test_semiannual_rate_cpi_missing_warning(self):
        data = {"cpi": [{"month": "2026-09", "value": "306"}], "rates": [rate()]}
        self.verdict(data, contains="missing CPI-U month(s) 2026-03")
        data["cpi"] = []
        out = self.verdict(data, contains="missing CPI-U month(s) 2026-03, 2026-09")
        self.assertEqual(out.count("cpi-missing warning"), 1)
        del data["cpi"]
        out = self.verdict(data, contains="skipped: semiannual-rate")
        self.assertNotIn("cpi-missing warning", out)

    def test_composite_rate_regulation_example(self):
        self.verdict({"rates": [rate("2.00", "0.28", "2.57")]})

    def test_composite_rate_deflation_zero_floor(self):
        data = {"cpi": [{"month": "2026-03", "value": "300.000"}, {"month": "2026-09", "value": "297.000"}], "rates": [rate("0.30", "-1.00", "0.00")]}
        self.verdict(data)
        self.verdict({"rates": [rate("0.00", "-0.80", "0.00")]})
        for value in ("-0.50", "0.01"):
            self.verdict({"rates": [rate("0.00", "-0.80", value)]}, 1, "zero floor")

    def test_composite_rate_exact_tie_neighbours_and_mismatch(self):
        for value in ("2.50", "2.51"):
            self.verdict({"rates": [rate("0.50", "1.00", value)]}, contains="composite-rate note")
        out = self.verdict({"rates": [rate("0.50", "1.00", "2.52")]}, 1, "composite-rate error")
        self.assertNotIn("composite-rate note", out)

    def test_composite_rate_mismatch_and_fixed_negative(self):
        self.verdict({"rates": [rate(composite="5.52")]}, 1, "composite-rate error")
        out = self.verdict({"rates": [rate(fixed="-0.10")]}, 1, "fixed-negative error")
        self.assertNotIn("composite-rate error", out)

    def test_rate_period_valid_and_errors(self):
        for issue, start, announced in (("2026-03-01", "2026-09-01", "2026-05-01"), ("2026-03-01", "2026-03-01", "2025-11-01"), ("2026-11-01", "2026-11-01", "2026-11-01")):
            self.verdict({"bonds": [bond(issue=issue, periods=[{"start": start, "announced": announced}])]})
        self.verdict({"bonds": [bond(periods=[{"start": "2026-09-01", "announced": "2026-11-01"}])]}, 1, "wrong-announcement error")
        for start, announced in (("2026-10-01", "2026-05-01"), ("2026-09-02", "2026-05-01"), ("2025-09-01", "2025-05-01")):
            self.verdict({"bonds": [bond(periods=[{"start": start, "announced": announced}])]}, 1, "bad-period-start error")

    def test_redeem_windows_early_penalty_and_five_years(self):
        cases = (("2027-08-31", 1, "redeem-too-early error", "11 whole months"), ("2026-08-01", 1, "redeem-too-early error", "-1 whole months"), ("2027-09-01", 0, "valued-as-of note", "2027-06 (9 months of interest"), ("2028-03-01", 0, "valued-as-of note", "2027-12 (15 months of interest; value is never below purchase price)"), ("2031-08-01", 0, "valued-as-of note", "56 months of interest"), ("2031-09-01", 0, "redeem-no-penalty note", "no penalty (60 months held)"))
        for redeem, code, finding, message in cases:
            out = self.verdict({"bonds": [bond(issue="2026-09-01", redeem=redeem)]}, code, message)
            self.assertIn(finding, out)
        # 31 CFR 359.6: bonds issued January 2003 or earlier have a 6-month minimum; February 2003+ have a 12-month minimum.
        historical = (
            ("2002-11-01", "2003-04-30", 1, "redeem-too-early error", "minimum 6"),
            ("2002-11-01", "2003-06-01", 0, "valued-as-of note", "2003-03 (4 months of interest"),
            ("2003-01-31", "2003-07-01", 0, "valued-as-of note", "2003-04 (3 months of interest"),
            ("2003-02-01", "2003-09-01", 1, "redeem-too-early error", "minimum 12"),
            ("2003-02-01", "2004-02-01", 0, "valued-as-of note", "2003-11 (9 months of interest"),
        )
        for issue, redeem, code, finding, message in historical:
            out = self.verdict({"bonds": [bond(channel="paper", issue=issue, redeem=redeem, amount="100.00")]}, code, message)
            self.assertIn(finding, out)

    def test_purchase_minimum_precision_and_boundary(self):
        for amount, code in (("24.99", 1), ("25.00", 0), ("25.000", 1), ("25.001", 1)):
            self.verdict({"bonds": [bond(amount=amount)]}, code, "purchase-minimum error" if code else "errors=0")
        for issue, amount, code in (
            ("2024-12-01", "25.00", 1),
            ("2024-12-01", "49.99", 1),
            ("2024-12-01", "50.00", 0),
            ("2024-12-01", "50.000", 1),
            ("2024-12-01", "75.00", 1),
            ("2024-12-01", "150.00", 0),
            ("2002-11-01", "25.00", 1),
            ("2002-11-01", "75.00", 0),
            ("2002-11-01", "60.00", 1),
        ):
            self.verdict({"bonds": [bond(channel="paper", issue=issue, amount=amount)]}, code, "purchase-minimum error" if code else "errors=0")

    def test_purchase_limit_electronic_vs_paper_and_years(self):
        first = bond(id="a", amount="6000.00")
        second = bond(id="b", amount="4000.00")
        self.verdict({"bonds": [first, second]})
        second["amount"] = "4000.01"
        self.verdict({"bonds": [first, second]}, 1, "purchase-limit error o1/2026")
        for changes in ({"issue": "2027-03-01"}, {"owner": "o2"}, {"channel": "paper", "issue": "2024-12-01", "amount": "4050.00"}):
            self.verdict({"bonds": [first, {**second, **changes}]})

    def test_paper_ended_cutoff(self):
        self.verdict({"bonds": [bond(channel="paper", issue="2024-12-31")]})
        self.verdict({"bonds": [bond(channel="paper", issue="2025-01-01")]}, 1, "paper-ended error")

    def test_cli_missing_extra_unknown_args_and_missing_file(self):
        for args in ((), ("a", "b"), ("--bogus",), ("--he",), ("samples/absent.json",)):
            result = self.run_cli(args=args)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("error:", result.stderr)
        for arg in ("--help", "-h"):
            self.assertEqual(self.run_cli(args=(arg,)).returncode, 0)

    def test_invalid_json_and_fail_closed_allowlist_exit_2(self):
        invalid = ['{', '[]', '{"unknown":[]}', '{"cpi":[],"cpi":[]}', '{"cpi":NaN}', '{"cpi":Infinity}', '{"cpi":-Infinity}', '{"cpi":[{"month":"2026-03","value":1.5}]}']
        docs = [{"rates": [rate(fixed="-0.00")]}, {"rates": [rate(fixed="1.0")]}, {"bonds": [bond(id="b1\n")]}, {"rates": [rate(date="2026-06-01")]}, {"bonds": [bond(issue="2026-02-30")]}, {"rates": [rate(date="1000-05-01")]}, {"cpi": [{"month": "2026-03", "value": "0"}]}, {"bonds": [bond(amount="-25.00")]}, {"bonds": [bond(channel="other")]}, {"cpi": [{"month": "2026-03", "value": "1"}] * 2}, {"rates": [rate(), rate()]}, {"bonds": [bond(), bond()]}, {"bonds": [bond(periods=[{"start": "2026-09-01", "announced": "2026-05-01"}] * 2)]}, {"cpi": [{"month": "2026-03"}]}, {"rates": [{"set": "2026-11-01"}]}, {"bonds": [{"id": "b1"}]}, {"bonds": [bond(periods=[{"start": "2026-09-01"}])]}, {"bonds": [bond(redeem=None)]}, {"bonds": [bond(extra=1)]}]
        invalid.extend(json.dumps(doc) for doc in docs)
        for raw in invalid:
            with self.subTest(raw=raw):
                result = self.run_cli(raw=raw)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertIn("error:", result.stderr)


if __name__ == "__main__":
    unittest.main()
