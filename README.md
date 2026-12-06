# ibond-rate-check

Offline checker for Series I savings bond inflation and composite rate arithmetic, holding periods, and purchase limits.

[![Checks](https://github.com/bde-labs/ibond-rate-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/ibond-rate-check/actions/workflows/checks.yml) ![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.11+, zero dependencies):

```sh
# Run without installing on a JSON input file (or pipe JSON to '-')
uvx --from git+https://github.com/bde-labs/ibond-rate-check ibond-rate-check rates.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/ibond-rate-check
ibond-rate-check rates.json

# Or clone the repository and run on the bundled synthetic samples
git clone https://github.com/bde-labs/ibond-rate-check.git && cd ibond-rate-check
python3 -B -m ibond_rate_check samples/clean-full.json
cat samples/error.json | python3 -B -m ibond_rate_check -
```

Example output from `samples/clean-full.json` (exits 0):

```text
summary: errors=0 warnings=0 notes=0
counts: semiannual-rate=0 cpi-missing=0 composite-rate=0 fixed-negative=0 bad-period-start=0 wrong-announcement=0 redeem-too-early=0 valued-as-of=0 redeem-no-penalty=0 purchase-minimum=0 purchase-limit=0 paper-ended=0
skipped: none
```

Example output from `samples/error.json` (exits 1):

```text
purchase-minimum error b1: amount 24.99 violates $25.00 minimum or 2-decimal maximum
summary: errors=1 warnings=0 notes=0
counts: semiannual-rate=0 cpi-missing=0 composite-rate=0 fixed-negative=0 bad-period-start=0 wrong-announcement=0 redeem-too-early=0 valued-as-of=0 redeem-no-penalty=0 purchase-minimum=1 purchase-limit=0 paper-ended=0
skipped: semiannual-rate, composite-rate, rate-period
```

## Overview

Check synthetic Series I savings bond rate arithmetic and holding and purchase rules offline. Python 3.11 or later is required; there are no third-party dependencies or network calls.

Run `python3 -B -m ibond_rate_check samples/clean-full.json`, or pipe JSON to `python3 -B -m ibond_rate_check -`. Run `bash check` to run the offline unit tests and sample check.

## Input and output

Input is a JSON object with optional `cpi`, `rates`, and `bonds` arrays; see `samples/` for the synthetic fields. Numeric values must be strings. Dates use `YYYY-MM-DD`. Output lists findings, counts, and skipped check groups. Exit status is `0` for no errors, `1` for findings with errors, and `2` for invalid input or invocation.

## Rules and scope

The tool checks semiannual inflation and composite rate arithmetic, rate periods, redemption timing, and purchase minimums and limits. Rules reflect TreasuryDirect pages and 31 CFR Part 359 as read on Dec 1, 2026 and can change.

The tool checks rate arithmetic and holding and purchase rules only. It does not compute redemption values; Treasury publishes value tables. It is not tax or investment advice. A clean result does not mean a rate sheet matches Treasury's.

Semiannual inflation uses CPI-U as first reported; a later revision is not used (31 CFR Part 359, Appendix C). Neither TreasuryDirect nor 31 CFR 359.6 states which day the 12th month ends, so `redeem-too-early` uses whole-month arithmetic. Treasury does not state a rounding mode on an exact composite-rate tie, so either neighbour is accepted with a note.

## Contributing

Bug reports, edge-case fixtures, and rule feedback are welcome via [Issues](https://github.com/bde-labs/ibond-rate-check/issues) and [Discussions](https://github.com/bde-labs/ibond-rate-check/discussions). Run `bash check` locally before opening a pull request.
