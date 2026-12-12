"""Summarise a synthetic events CSV into one counted row per event group.

Usage: python -m src.logsum [--min-count N] INPUT.csv OUTPUT.csv
"""

import argparse
import csv
import sys
from datetime import UTC, datetime
from pathlib import Path

OUTPUT_HEADER = ["level", "service", "message", "count", "first_seen", "last_seen"]
REQUIRED_COLUMNS = ("timestamp", "level", "service", "message")
UNKNOWN_LEVEL = "unknown"

EXIT_OK = 0
EXIT_UNEXPECTED = 1
EXIT_BAD_INPUT = 2


class BadInput(Exception):
    """Bad usage or bad input: reported on stderr, exit 2, no output written."""


def parse_instant(raw):
    """Return an aware UTC datetime for an ISO 8601 value, or None if empty or malformed."""
    text = raw.strip()
    if not text:
        return None
    try:
        instant = datetime.fromisoformat(text)
    except ValueError:
        return None
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=UTC)
    return instant


def normalise_level(raw):
    return raw.strip().lower() or UNKNOWN_LEVEL


def normalise_service(raw):
    return raw.strip()


def normalise_message(raw):
    return " ".join(raw.split())


def read_records(input_path):
    """I/O only: return (records, skipped). Each record is (raw_level, raw_service, raw_message, raw_ts)."""
    records = []
    skipped = 0
    try:
        with open(input_path, encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh)
            try:
                header = next(reader)
            except StopIteration:
                raise BadInput("input is empty: no header row") from None
            names = [name.strip() for name in header]
            missing = [column for column in REQUIRED_COLUMNS if column not in names]
            if missing:
                raise BadInput("missing required column(s): " + ", ".join(missing))
            index = {column: names.index(column) for column in REQUIRED_COLUMNS}
            width = len(names)
            for row in reader:
                if not row:
                    continue
                if len(row) < width:
                    skipped += 1
                    continue
                records.append(
                    (
                        row[index["level"]],
                        row[index["service"]],
                        row[index["message"]],
                        row[index["timestamp"]],
                    )
                )
    except UnicodeDecodeError as exc:
        raise BadInput(f"input is not valid UTF-8: {exc}") from None
    return records, skipped


def aggregate(records):
    """Pure: group records by normalised key. Return (groups, malformed_timestamp_count)."""
    groups = {}
    malformed = 0
    for raw_level, raw_service, raw_message, raw_ts in records:
        key = (normalise_level(raw_level), normalise_service(raw_service), normalise_message(raw_message))
        group = groups.setdefault(key, {"count": 0, "first": None, "last": None})
        group["count"] += 1
        instant = parse_instant(raw_ts)
        if instant is None:
            malformed += 1
            continue
        if group["first"] is None or instant < group["first"][0]:
            group["first"] = (instant, raw_ts)
        if group["last"] is None or instant > group["last"][0]:
            group["last"] = (instant, raw_ts)
    return groups, malformed


def build_rows(groups, min_count):
    """Pure: apply the --min-count filter and return output rows in the spec's sort order."""
    keyed_rows = []
    for (level, service, message), group in groups.items():
        if min_count is not None and group["count"] < min_count:
            continue
        first_seen = group["first"][1] if group["first"] else ""
        last_seen = group["last"][1] if group["last"] else ""
        out_row = [level, service, message, str(group["count"]), first_seen, last_seen]
        keyed_rows.append(((-group["count"], level, service, message), out_row))
    keyed_rows.sort(key=lambda item: item[0])
    return [out_row for _, out_row in keyed_rows]


def summarise(input_path, min_count):
    """Read INPUT and return the output rows. Emits stderr warnings. Raises BadInput."""
    records, skipped = read_records(input_path)
    groups, malformed = aggregate(records)
    if skipped:
        print(f"logsum: warning: skipped {skipped} row(s) with fewer fields than the header", file=sys.stderr)
    if malformed:
        print(
            f"logsum: warning: {malformed} row(s) with malformed or empty timestamp "
            "counted but ignored for first_seen/last_seen",
            file=sys.stderr,
        )
    return build_rows(groups, min_count)


def write_output(output_path, rows):
    with open(output_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(OUTPUT_HEADER)
        writer.writerows(rows)


def same_path(first, second):
    return Path(first).resolve() == Path(second).resolve()


def positive_int(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not an integer: {value!r}") from None
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be an integer >= 1: {value!r}")
    return number


def build_parser():
    parser = argparse.ArgumentParser(
        prog="python -m src.logsum",
        description="Collapse an events CSV into one counted row per event group.",
    )
    parser.add_argument(
        "--min-count",
        type=positive_int,
        default=None,
        metavar="N",
        help="only write groups whose count is at least N",
    )
    parser.add_argument("input", metavar="INPUT.csv")
    parser.add_argument("output", metavar="OUTPUT.csv")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if same_path(args.input, args.output):
            raise BadInput("output path is the same as the input path; refusing to overwrite input")
        rows = summarise(args.input, args.min_count)
        write_output(args.output, rows)
    except (BadInput, OSError) as exc:
        print(f"logsum: error: {exc}", file=sys.stderr)
        return EXIT_BAD_INPUT
    except Exception as exc:  # noqa: BLE001 - spec requires exit 1 for any unexpected error
        print(f"logsum: unexpected error: {exc}", file=sys.stderr)
        return EXIT_UNEXPECTED
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
