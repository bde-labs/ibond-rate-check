"""Strict validation of the input document."""
from datetime import date
from decimal import Decimal
import re
from typing import Any


class InvalidInput(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise InvalidInput(message)


def keys(obj: Any, required: set[str], allowed: set[str]) -> None:
    require(isinstance(obj, dict), "expected an object")
    require(required <= obj.keys() and obj.keys() <= allowed, "invalid object keys")


def pattern(value: Any, expression: str) -> None:
    require(isinstance(value, str) and re.fullmatch(expression, value) is not None, "invalid string format")


def calendar(value: Any, minimum: int = 1000) -> date:
    pattern(value, r"\d{4}-\d{2}-\d{2}")
    try:
        result = date.fromisoformat(value)
    except ValueError as exc:
        raise InvalidInput("invalid calendar date") from exc
    require(result.year >= minimum, "year out of range")
    return result


def unique(seen: set[str], value: str) -> None:
    require(value not in seen, "duplicate value")
    seen.add(value)


def validate(data: Any) -> Any:
    keys(data, set(), {"cpi", "rates", "bonds"})
    for name in data:
        require(isinstance(data[name], list), f"{name} must be a list")
    seen: set[str] = set()
    for row in data.get("cpi", []):
        keys(row, {"month", "value"}, {"month", "value"})
        pattern(row["month"], r"\d{4}-(0[1-9]|1[0-2])")
        require(int(row["month"][:4]) >= 1000, "year out of range")
        unique(seen, row["month"])
        pattern(row["value"], r"(?:0|[1-9]\d*)(?:\.\d+)?")
        require(Decimal(row["value"]) > 0, "CPI must be positive")
    seen = set()
    for row in data.get("rates", []):
        keys(row, {"set", "fixed", "inflation", "composite"}, {"set", "fixed", "inflation", "composite"})
        day = calendar(row["set"], 1001)
        require((day.month, day.day) in {(5, 1), (11, 1)}, "invalid rate set date")
        unique(seen, row["set"])
        for name in ("fixed", "inflation", "composite"):
            pattern(row[name], r"-?(?:0|[1-9]\d*)\.\d{2}")
            require(row[name] != "-0.00", "negative zero rate")
    seen = set()
    for row in data.get("bonds", []):
        required = {"id", "owner", "channel", "issue", "amount"}
        keys(row, required, required | {"redeem", "periods"})
        for name in ("id", "owner"):
            pattern(row[name], r"[A-Za-z0-9._-]+")
        unique(seen, row["id"])
        require(row["channel"] in ("electronic", "paper"), "invalid channel")
        calendar(row["issue"])
        pattern(row["amount"], r"(?:0|[1-9]\d*)(?:\.\d+)?")
        if "redeem" in row:
            calendar(row["redeem"])
        if "periods" in row:
            require(isinstance(row["periods"], list), "periods must be a list")
            starts = set()
            for period in row["periods"]:
                keys(period, {"start", "announced"}, {"start", "announced"})
                calendar(period["start"], 1001)
                calendar(period["announced"])
                unique(starts, period["start"])
    return data
