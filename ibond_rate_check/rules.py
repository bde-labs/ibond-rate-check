"""Apply the checks in their documented order."""
from datetime import date
from decimal import Decimal, localcontext, ROUND_FLOOR, ROUND_HALF_UP
from typing import Any

Finding = tuple[str, str, str, str]

IDS = ("semiannual-rate", "cpi-missing", "composite-rate", "fixed-negative", "bad-period-start", "wrong-announcement", "redeem-too-early", "valued-as-of", "redeem-no-penalty", "purchase-minimum", "purchase-limit", "paper-ended")


def plain(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if value == 0 else text


def check(data: dict[str, Any]) -> tuple[list[Finding], list[str]]:
    findings: list[Finding] = []
    skipped: list[str] = []

    def emit(kind: str, severity: str, identifier: str, message: str) -> None:
        findings.append((kind, severity, identifier, message))

    if "rates" not in data or "cpi" not in data:
        skipped.append("semiannual-rate")
    else:
        cpi = {row["month"]: Decimal(row["value"]) for row in data["cpi"]}
        for row in data["rates"]:
            year = int(row["set"][:4])
            prior, curr = ((f"{year - 1:04d}-09", f"{year:04d}-03") if row["set"][5:7] == "05" else (f"{year:04d}-03", f"{year:04d}-09"))
            missing = [month for month in (prior, curr) if month not in cpi]
            if missing:
                emit("cpi-missing", "warning", row["set"], f"missing CPI-U month(s) {', '.join(missing)}")
                continue
            with localcontext() as ctx:
                ctx.prec = 50
                raw = ((cpi[curr] - cpi[prior]) / cpi[prior]) * Decimal("100")
                ctx.prec = max(50, raw.adjusted() + 3)
                expected = raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if expected == 0:
                expected = abs(expected)
            inflation = Decimal(row["inflation"])
            if inflation != expected:
                emit("semiannual-rate", "error", row["set"], f"published inflation {inflation:.2f}% != expected {expected:.2f}% from {prior} to {curr}")
    if "rates" not in data:
        skipped.append("composite-rate")
    else:
        for row in data["rates"]:
            fixed, inflation, published = (Decimal(row[k]) for k in ("fixed", "inflation", "composite"))
            if fixed < 0:
                emit("fixed-negative", "error", row["set"], f"fixed rate {fixed:.2f}% is below 0.00%")
                continue
            with localcontext() as ctx:
                ctx.prec = max(50, len(row["fixed"]) + len(row["inflation"]) + 20)
                f, s = fixed / Decimal(100), inflation / Decimal(100)
                a = f + Decimal(2) * s + f * s
                b = ((f / Decimal(2)) + s + s * (f / Decimal(2))) * Decimal(2)
                assert a == b
                raw = a * Decimal(100)
                raw_str = plain(raw)
                if raw <= 0:
                    if published != 0:
                        emit("composite-rate", "error", row["set"], f"published composite {published:.2f}% != expected 0.00% (raw {raw_str}%, zero floor)")
                else:
                    low = raw.quantize(Decimal("0.01"), rounding=ROUND_FLOOR)
                    high = low + Decimal("0.01")
                    if raw - low == Decimal("0.005"):
                        if published in (low, high):
                            emit("composite-rate", "note", row["set"], f"exact tie at {raw_str}%; accepted {published:.2f}% ({low:.2f}% or {high:.2f}% valid; rounding mode unspecified)")
                        else:
                            emit("composite-rate", "error", row["set"], f"published composite {published:.2f}% matches neither tie neighbour {low:.2f}% nor {high:.2f}% (raw {raw_str}%)")
                    else:
                        expected = raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                        if published != expected:
                            emit("composite-rate", "error", row["set"], f"published composite {published:.2f}% != expected {expected:.2f}% (raw {raw_str}%)")
    bonds = data.get("bonds", [])
    if "bonds" not in data or not any(bond.get("periods") for bond in bonds):
        skipped.append("rate-period")
    else:
        for bond in bonds:
            issue = date.fromisoformat(bond["issue"])
            m1, m2 = issue.month, ((issue.month - 1 + 6) % 12) + 1
            for period in bond.get("periods", []):
                start = date.fromisoformat(period["start"])
                identifier = f"{bond['id']}@{start}"
                if start.day != 1 or start.month not in (m1, m2) or (start.year, start.month) < (issue.year, issue.month):
                    emit("bad-period-start", "error", identifier, f"start {start} is not day 1 of rate-change months ({m1:02d}, {m2:02d}) on or after issue {issue}")
                expected = date(start.year - 1, 11, 1) if start.month <= 4 else date(start.year, 5 if start.month <= 10 else 11, 1)
                if period["announced"] != expected.isoformat():
                    emit("wrong-announcement", "error", identifier, f"announced {period['announced']} != expected {expected} for period starting {start}")
    if "bonds" not in data:
        skipped.append("redeem-and-limits")
    else:
        groups = {}
        for bond in bonds:
            issue = date.fromisoformat(bond["issue"])
            if "redeem" in bond:
                redeem = date.fromisoformat(bond["redeem"])
                months = (redeem.year - issue.year) * 12 + redeem.month - issue.month
                min_months = 6 if issue < date(2003, 2, 1) else 12
                if months < min_months:
                    emit("redeem-too-early", "error", bond["id"], f"redeem {redeem} is {months} whole months after issue {issue} (minimum {min_months})")
                elif months < 60:
                    year, month = divmod(redeem.year * 12 + redeem.month - 1 - 3, 12)
                    emit("valued-as-of", "note", bond["id"], f"{year:04d}-{month + 1:02d} ({months - 3} months of interest; value is never below purchase price)")
                else:
                    emit("redeem-no-penalty", "note", bond["id"], f"no penalty ({months} months held)")
            amount = Decimal(bond["amount"])
            if bond["channel"] == "paper":
                valid_paper = False
                if -amount.as_tuple().exponent <= 2 and amount >= Decimal("50.00"):
                    with localcontext() as ctx:
                        ctx.prec = max(50, len(bond["amount"]) + 10)
                        valid_paper = (amount % Decimal("50") == 0) or (issue < date(2012, 1, 1) and amount == Decimal("75"))
                if not valid_paper:
                    emit("purchase-minimum", "error", bond["id"], f"paper amount {amount} violates $50.00 minimum, $50 increments, or 2-decimal maximum")
            elif amount < Decimal("25.00") or -amount.as_tuple().exponent > 2:
                emit("purchase-minimum", "error", bond["id"], f"amount {amount} violates $25.00 minimum or 2-decimal maximum")
            if bond["channel"] == "paper" and issue >= date(2025, 1, 1):
                emit("paper-ended", "error", bond["id"], f"paper I bonds are no longer sold on or after 2025-01-01 (issue {issue})")
            if bond["channel"] == "electronic":
                groups.setdefault((bond["owner"], issue.year), []).append((amount, bond["id"]))
        for (owner, year), entries in sorted(groups.items()):
            with localcontext() as ctx:
                ctx.prec = max(50, sum(len(v.as_tuple().digits) + abs(v.as_tuple().exponent) for v, _ in entries) + 10)
                total = sum((value for value, _ in entries), Decimal(0))
            if total > Decimal("10000.00"):
                total_str = f"{total:.2f}" if -total.as_tuple().exponent <= 2 else format(total, "f")
                emit("purchase-limit", "error", f"{owner}/{year:04d}", f"electronic total {total_str} exceeds 10000.00 (bonds: {', '.join(identifier for _, identifier in entries)})")
    return findings, skipped


def render(findings: list[Finding], skipped: list[str]) -> str:
    lines = [f"{kind} {severity} {identifier}: {message}" for kind, severity, identifier, message in findings]
    lines.append("summary: " + " ".join(f"{severity}s={sum(item[1] == severity for item in findings)}" for severity in ("error", "warning", "note")))
    lines.append("counts: " + " ".join(f"{kind}={sum(item[0] == kind for item in findings)}" for kind in IDS))
    lines.append("skipped: " + (", ".join(skipped) if skipped else "none"))
    return "\n".join(lines)
