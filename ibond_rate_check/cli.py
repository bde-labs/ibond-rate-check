"""Command-line entry point."""
import argparse
from decimal import Decimal, DecimalException
import json
import sys
from typing import Any, NoReturn

from .rules import check, render
from .schema import InvalidInput, validate


def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in items:
        if key in result:
            raise InvalidInput("duplicate JSON key")
        result[key] = value
    return result


def constant(value: str) -> NoReturn:
    raise InvalidInput(f"invalid JSON constant {value}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Check synthetic I bond rates and holding rules offline.", allow_abbrev=False)
    parser.add_argument("input_path", help="JSON file path or - for standard input")
    args = parser.parse_args()
    try:
        if args.input_path == "-":
            content = sys.stdin.buffer.read().decode("utf-8")
        else:
            with open(args.input_path, encoding="utf-8") as source:
                content = source.read()
        data = json.loads(content, parse_float=Decimal, parse_constant=constant, object_pairs_hook=pairs)
        validate(data)
        findings, skipped = check(data)
    except (OSError, UnicodeError, ValueError, RecursionError, DecimalException) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(render(findings, skipped))
    return 1 if any(item[1] == "error" for item in findings) else 0
