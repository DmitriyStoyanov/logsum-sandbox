# spec.md — logsum

Status: Signed. Written before any code exists.

## Goal
Collapse a synthetic `events.csv` log export into one counted row per distinct event group, so a reader sees
what repeats and when it first and last appeared.

## Inputs
- One CSV file, UTF-8, with a header row containing at least: `timestamp`, `level`, `service`, `message`.
- Extra columns are ignored. Column order does not matter (columns are read by header name).
- `timestamp` is ISO 8601 (e.g. `2026-12-01T10:15:30Z` or `2026-12-01T10:15:30+00:00`). A value without a
  zone is treated as UTC.
- `service` values in the sandbox: `checkout-service`, `cart-api`, `identity-service`, `inventory-api`.
  The program does not validate this list.

## Outputs
- One CSV file, UTF-8, header `level,service,message,count,first_seen,last_seen`.
- One row per group (see Grouping rule). Rows sorted by `count` descending, then `level`, `service`,
  `message` ascending, so the same input always gives the same bytes.
- `first_seen` / `last_seen` are written exactly as they appear in the source row they came from.
- An existing output file is overwritten.

## Normalisation rules
Applied only to build the group key and the written `level`/`message` values:
- `level`: strip surrounding whitespace, lowercase. (`ERROR`, ` error ` -> `error`.)
- `service`: strip surrounding whitespace. Case is kept; `Cart-API` and `cart-api` are different services.
- `message`: strip surrounding whitespace, collapse every internal run of whitespace to one space. Case is
  kept. Digits, IDs and hashes are NOT masked: `order 17 failed` and `order 18 failed` are different groups.

## Grouping rule
Group key = (normalised `level`, normalised `service`, normalised `message`). Two rows with the same key
are one group.

## Aggregation
- `count` = number of rows in the group (including rows with a malformed timestamp).
- `first_seen` = earliest valid timestamp in the group; `last_seen` = latest valid timestamp in the group.
  Compared as parsed instants, not as strings.
- If a group has no valid timestamp, `first_seen` and `last_seen` are empty.

## Edge cases
| Case | Behaviour |
|---|---|
| `level` empty or whitespace only | Row kept; level becomes `unknown`. |
| `service` or `message` empty | Row kept; the empty string is part of the key. |
| `timestamp` malformed or empty | Row kept and counted; ignored for `first_seen`/`last_seen`; one warning line per run on stderr with the number of such rows. |
| Row has fewer fields than the header | Row skipped; counted in one stderr warning with the number skipped. |
| Header only, no data rows | Output is the header only; exit 0. |
| Zero-byte input or header missing a required column | No output written; error on stderr; exit 2. |
| Input file missing or unreadable | Error on stderr; exit 2. |
| Output path equals input path | Refused before reading; exit 2. |
| Quoted fields, embedded commas or newlines | Handled by Python `csv`; output quoted by the same module. |

## CLI
`python -m src.logsum [--min-count N] INPUT.csv OUTPUT.csv`
- Exactly two positional arguments; `-h/--help` prints usage and exits 0.
- Flags: `-h/--help` and optional `--min-count N`. No other flags.
- `--min-count N`: N must be an integer >= 1. Without the flag, all groups are output. With the flag, only
  groups with `count >= N` are written. The filter runs after grouping; the `count` column is unchanged.
  If no group passes, the output is the header only and exit is 0. N < 1, a non-integer, or a missing
  value gives an error on stderr, exit 2, and no output is written. Warnings are still computed on all
  input rows.
- Exit codes: `0` success (warnings allowed), `2` bad usage or bad input (see Edge cases), `1` any
  unexpected error.
- Python 3.11 standard library only (`csv`, `argparse`, `datetime`).

## Out of scope
- Live tailing, stdin/stdout streaming, multi-file merge, concurrent writes to one output.
- Masking numbers, IDs or timestamps inside `message`; fuzzy or similarity grouping.
- Filtering other than `--min-count`, time windows, top-N, other output formats, non-UTF-8 input.
- Any third-party library, any real or production log data.

## Signed off
Dmitry Stoyanov, 12.12.2026

## Implementation notes
- Written by the tutor in write mode from this draft spec (not signed off at the time), then run once on `data/sample_events.csv`; `data/summary.csv` matches the spec by hand-check, counts add up (8 kept rows + 1 skipped = 9 data rows).
- Decision: the spec does not say what to do with a UTF-8 BOM. The code reads with `utf-8-sig`, so an Excel-exported file still finds the `timestamp` header. Add this to the spec if you agree.
- Gaps the spec left open, filled by the code (confirm or change): a blank line counts as a row with fewer fields (skipped, warned); a non-UTF-8 file exits 2; a failure writing the output file exits 1; header names are matched exactly (no trimming).
- Surprise to check: the `warn` group has an empty `first_seen`/`last_seen` because its only timestamp is malformed; the short row (`WARN,identity-service` without message) was skipped, not counted.
