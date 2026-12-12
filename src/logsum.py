"""logsum: collapse an events.csv log export into one counted row per event group.

Implements spec.md. Python standard library only.
Usage: python -m src.logsum [--min-count N] INPUT.csv OUTPUT.csv
"""
import argparse
import csv
import os
import re
import sys
from datetime import UTC, datetime

REQUIRED = ("timestamp", "level", "service", "message")
OUT_HEADER = ["level", "service", "message", "count", "first_seen", "last_seen"]


class BadInput(Exception):
    """Bad usage or bad input: exit code 2."""


def positive_int(value):
    """argparse type for --min-count: a plain integer >= 1. Regex, not int(), so '+2' and ' 2' are rejected."""
    if not re.fullmatch(r"[0-9]+", value) or int(value) < 1:
        raise argparse.ArgumentTypeError("must be an integer >= 1")
    return int(value)


def parse_ts(value):
    """Return an aware datetime, or None if empty/malformed. No zone -> UTC."""
    value = value.strip()
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


def norm_level(value):
    return value.strip().lower() or "unknown"


def norm_message(value):
    return " ".join(value.split())


def read_header(reader, path):
    """Validate the header row; return (column index by name, header width)."""
    header = next(reader, None)
    if header is None:
        raise BadInput(f"input file has no header: {path}")
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise BadInput("header is missing required column(s): " + ", ".join(missing))
    return {name: header.index(name) for name in REQUIRED}, len(header)


def add_to_group(groups, key, raw_ts):
    """Count one row in its group; return True if its timestamp was valid."""
    g = groups.setdefault(key, [0, None, "", None, ""])  # [count, first_dt, first_raw, last_dt, last_raw]
    g[0] += 1
    dt = parse_ts(raw_ts)
    if dt is None:
        return False
    if g[1] is None or dt < g[1]:
        g[1], g[2] = dt, raw_ts
    if g[3] is None or dt > g[3]:
        g[3], g[4] = dt, raw_ts
    return True


def summarise(path):
    """Read INPUT and return (rows, bad_ts, skipped). rows = output rows, unsorted."""
    groups = {}
    bad_ts = skipped = 0
    try:
        if os.path.getsize(path) == 0:
            raise BadInput(f"input file is empty (zero bytes): {path}")
        # utf-8-sig tolerates a BOM so the first header name still matches.
        with open(path, newline="", encoding="utf-8-sig") as fh:
            reader = csv.reader(fh)
            idx, width = read_header(reader, path)
            for row in reader:
                if len(row) < width:
                    skipped += 1
                    continue
                key = (
                    norm_level(row[idx["level"]]),
                    row[idx["service"]].strip(),
                    norm_message(row[idx["message"]]),
                )
                if not add_to_group(groups, key, row[idx["timestamp"]]):
                    bad_ts += 1
    except (OSError, UnicodeDecodeError) as exc:
        raise BadInput(f"cannot read input {path}: {exc}") from exc
    except csv.Error as exc:
        raise BadInput(f"cannot parse input {path}: {exc}") from exc

    rows = [[lv, sv, msg, g[0], g[2], g[4]] for (lv, sv, msg), g in groups.items()]
    return rows, bad_ts, skipped


def same_file(a, b):
    if os.path.exists(b) and os.path.exists(a):
        return os.path.samefile(a, b)
    return os.path.realpath(a) == os.path.realpath(b)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m src.logsum",
        description="Collapse an events.csv into one counted row per event group.",
    )
    parser.add_argument("--min-count", type=positive_int, metavar="N", default=None,
                        help="only output groups with count >= N (integer >= 1)")
    parser.add_argument("input", metavar="INPUT.csv")
    parser.add_argument("output", metavar="OUTPUT.csv")
    args = parser.parse_args(argv)  # bad usage -> argparse exits 2, --help exits 0

    try:
        if same_file(args.input, args.output):
            raise BadInput("output path equals input path; refusing")
        rows, bad_ts, skipped = summarise(args.input)
    except BadInput as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if bad_ts:
        print(f"warning: {bad_ts} row(s) with malformed or empty timestamp "
              "(counted, ignored for first_seen/last_seen)", file=sys.stderr)
    if skipped:
        print(f"warning: {skipped} row(s) skipped: fewer fields than the header", file=sys.stderr)

    if args.min_count is not None:  # applied after grouping; warnings above already cover all rows
        rows = [r for r in rows if r[3] >= args.min_count]

    # count desc, then level, service, message ascending
    rows.sort(key=lambda r: (-r[3], r[0], r[1], r[2]))
    with open(args.output, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(OUT_HEADER)
        writer.writerows(rows)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001  spec: exit 1 for any unexpected error
        print(f"unexpected error: {exc}", file=sys.stderr)
        sys.exit(1)
