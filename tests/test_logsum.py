"""Black-box tests for logsum, written from /tmp/w4/spec-only.md.

Every test drives the CLI through subprocess:
    python -m src.logsum INPUT.csv OUTPUT.csv
with cwd set to the sandbox repository. No implementation helpers are imported.
Each test docstring names the spec rule it covers.
"""

import csv
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = str(Path(__file__).resolve().parent.parent)
INPUT_HEADER = "timestamp,level,service,message"
OUTPUT_HEADER = ["level", "service", "message", "count", "first_seen", "last_seen"]
TS1 = "2026-12-01T10:00:00Z"
TS2 = "2026-12-01T10:30:00Z"


def run_cli(*args):
    """Invoke the CLI exactly as the spec describes, from the sandbox root."""
    return subprocess.run(
        [sys.executable, "-m", "src.logsum", *[str(a) for a in args]],
        check=False,
        cwd=REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return str(path)


def make_input(tmp_path, *lines, header=INPUT_HEADER, name="in.csv"):
    body = "\n".join((header, *lines)) + "\n"
    return write_text(tmp_path / name, body)


def run_on(tmp_path, *lines, header=INPUT_HEADER):
    """Write an input CSV from inline lines, run the CLI, return (result, output path)."""
    src = make_input(tmp_path, *lines, header=header)
    dst = str(tmp_path / "out.csv")
    return run_cli(src, dst), dst


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.reader(fh))


def data_by_key(rows):
    """Map (level, service, message) -> row for order-independent assertions."""
    return {(r[0], r[1], r[2]): r for r in rows[1:]}


def stderr_lines(result):
    return [line for line in result.stderr.splitlines() if line.strip()]


def assert_ok(result):
    assert result.returncode == 0, f"expected exit 0, got {result.returncode}: {result.stderr}"


def test_identical_rows_form_one_group_with_count_and_range(tmp_path):
    """Grouping rule + Aggregation: rows with the same key are one group; count is the row
    count; first_seen/last_seen are the earliest/latest timestamps. Output header is exact."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},error,checkout-service,payment declined",
        "2026-12-01T10:05:00Z,error,checkout-service,payment declined",
        f"{TS2},error,checkout-service,payment declined",
        "2026-12-01T10:15:00Z,info,cart-api,cart loaded",
    )
    assert_ok(result)
    rows = read_rows(dst)
    assert rows[0] == OUTPUT_HEADER
    groups = data_by_key(rows)
    assert groups[("error", "checkout-service", "payment declined")] == [
        "error", "checkout-service", "payment declined", "3", TS1, TS2,
    ]
    # A single-row group has first_seen == last_seen.
    assert groups[("info", "cart-api", "cart loaded")] == [
        "info", "cart-api", "cart loaded", "1", "2026-12-01T10:15:00Z", "2026-12-01T10:15:00Z",
    ]
    assert len(rows) == 3


def test_digits_ids_and_hashes_are_not_masked(tmp_path):
    """Normalisation (message): digits are NOT masked, so 'order 17 failed' and
    'order 18 failed' are different groups."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},error,checkout-service,order 17 failed",
        f"{TS1},error,checkout-service,order 18 failed",
    )
    assert_ok(result)
    groups = data_by_key(read_rows(dst))
    assert groups[("error", "checkout-service", "order 17 failed")][3] == "1"
    assert groups[("error", "checkout-service", "order 18 failed")][3] == "1"
    assert len(groups) == 2


def test_level_is_lowercased_and_stripped(tmp_path):
    """Normalisation (level): strip surrounding whitespace and lowercase, so 'ERROR',
    ' error ' and 'Error' group together and are written as 'error'."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},ERROR,checkout-service,boom",
        f"{TS1},  error ,checkout-service,boom",
        f"{TS1},Error,checkout-service,boom",
    )
    assert_ok(result)
    rows = read_rows(dst)
    assert len(rows) == 2
    assert rows[1] == ["error", "checkout-service", "boom", "3", TS1, TS1]


def test_service_case_is_kept(tmp_path):
    """Normalisation (service): case is kept, so 'Cart-API' and 'cart-api' are different
    services and form separate groups."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},error,Cart-API,boom",
        f"{TS1},error,cart-api,boom",
    )
    assert_ok(result)
    rows = read_rows(dst)
    services = sorted(r[1] for r in rows[1:])
    assert services == ["Cart-API", "cart-api"]
    assert all(r[3] == "1" for r in rows[1:])


def test_service_surrounding_whitespace_is_stripped(tmp_path):
    """Normalisation (service): surrounding whitespace is stripped, so ' cart-api ' and
    'cart-api' are the same group, written as 'cart-api'."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},error, cart-api ,boom",
        f"{TS1},error,cart-api,boom",
    )
    assert_ok(result)
    rows = read_rows(dst)
    assert rows[1:] == [["error", "cart-api", "boom", "2", TS1, TS1]]


def test_message_whitespace_collapsed_and_case_kept(tmp_path):
    """Normalisation (message): strip surrounding whitespace and collapse internal whitespace
    runs to one space. Case is kept, so 'Payment declined' is a different group."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},error,checkout-service,payment declined",
        f"{TS1},error,checkout-service,  payment   declined  ",
        f"{TS1},error,checkout-service,payment\tdeclined",
        f"{TS1},error,checkout-service,Payment declined",
    )
    assert_ok(result)
    groups = data_by_key(read_rows(dst))
    assert groups[("error", "checkout-service", "payment declined")][3] == "3"
    assert groups[("error", "checkout-service", "Payment declined")][3] == "1"
    assert len(groups) == 2


def test_empty_or_blank_level_becomes_unknown(tmp_path):
    """Edge case: level empty or whitespace only -> row kept, level becomes 'unknown'."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},,checkout-service,boom",
        f"{TS1},   ,checkout-service,boom",
    )
    assert_ok(result)
    rows = read_rows(dst)
    assert rows[1:] == [["unknown", "checkout-service", "boom", "2", TS1, TS1]]


def test_empty_service_and_message_are_part_of_the_key(tmp_path):
    """Edge case: service or message empty -> row kept; the empty string is part of the key,
    so empty-message rows group with each other but not with non-empty messages."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},warn,,",
        f"{TS2},warn,,",
        f"{TS1},warn,checkout-service,",
        f"{TS1},warn,checkout-service,retry",
    )
    assert_ok(result)
    groups = data_by_key(read_rows(dst))
    assert groups[("warn", "", "")] == ["warn", "", "", "2", TS1, TS2]
    assert groups[("warn", "checkout-service", "")][3] == "1"
    assert groups[("warn", "checkout-service", "retry")][3] == "1"
    assert len(groups) == 3


def test_malformed_timestamp_counted_but_not_used_for_range(tmp_path):
    """Edge case + Aggregation: a malformed timestamp row is kept and counted, is ignored for
    first_seen/last_seen, and the run emits exactly one stderr warning line with the number
    of such rows (2 here, across two groups). Exit code stays 0."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},error,checkout-service,boom",
        "not-a-time,error,checkout-service,boom",
        f"{TS2},error,checkout-service,boom",
        "yesterday,warn,checkout-service,other",
    )
    assert_ok(result)
    groups = data_by_key(read_rows(dst))
    assert groups[("error", "checkout-service", "boom")] == [
        "error", "checkout-service", "boom", "3", TS1, TS2,
    ]
    assert groups[("warn", "checkout-service", "other")] == [
        "warn", "checkout-service", "other", "1", "", "",
    ]
    warnings = stderr_lines(result)
    assert len(warnings) == 1, result.stderr
    assert "2" in warnings[0]


def test_empty_timestamp_counted_and_warned(tmp_path):
    """Edge case: timestamp empty -> row kept and counted, ignored for first/last_seen,
    included in the single stderr warning with the number of such rows."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},error,checkout-service,boom",
        ",error,checkout-service,boom",
        ",error,checkout-service,boom",
    )
    assert_ok(result)
    rows = read_rows(dst)
    assert rows[1:] == [["error", "checkout-service", "boom", "3", TS1, TS1]]
    warnings = stderr_lines(result)
    assert len(warnings) == 1, result.stderr
    assert "2" in warnings[0]


def test_group_without_valid_timestamp_has_empty_range(tmp_path):
    """Aggregation: if a group has no valid timestamp, first_seen and last_seen are empty,
    but count still includes its rows."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},error,checkout-service,boom",
        "not-a-time,error,cart-api,stuck",
        ",error,cart-api,stuck",
    )
    assert_ok(result)
    groups = data_by_key(read_rows(dst))
    assert groups[("error", "cart-api", "stuck")] == ["error", "cart-api", "stuck", "2", "", ""]


def test_range_compared_as_instants_not_strings(tmp_path):
    """Aggregation: first_seen/last_seen are compared as parsed instants, not strings, and
    each is written exactly as it appears in its source row.
    '10:30+01:00' is 09:30Z, which is earlier than '10:00Z' even though it sorts later as text."""
    result, dst = run_on(
        tmp_path,
        "2026-12-01T10:30:00+01:00,error,checkout-service,boom",
        f"{TS1},error,checkout-service,boom",
    )
    assert_ok(result)
    rows = read_rows(dst)
    assert rows[1] == [
        "error", "checkout-service", "boom", "2",
        "2026-12-01T10:30:00+01:00",
        TS1,
    ]


def test_timestamp_without_zone_is_utc(tmp_path):
    """Inputs (timestamp): a value without a zone is treated as UTC. Naive '10:00:00' is
    10:00Z, which is later than '10:30+01:00' (09:30Z). The naive value is written unchanged."""
    result, dst = run_on(
        tmp_path,
        "2026-12-01T10:00:00,error,checkout-service,boom",
        "2026-12-01T10:30:00+01:00,error,checkout-service,boom",
    )
    assert_ok(result)
    rows = read_rows(dst)
    assert rows[1] == [
        "error", "checkout-service", "boom", "2",
        "2026-12-01T10:30:00+01:00",
        "2026-12-01T10:00:00",
    ]


def test_short_rows_skipped_with_one_warning(tmp_path):
    """Edge case: a row with fewer fields than the header is skipped and not counted; the
    run prints one stderr warning with the number skipped (2 here). Exit 0."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},error,checkout-service,boom",
        f"{TS2},error,checkout-service",
        f"{TS2},error",
    )
    assert_ok(result)
    rows = read_rows(dst)
    assert rows[1:] == [["error", "checkout-service", "boom", "1", TS1, TS1]]
    warnings = stderr_lines(result)
    assert len(warnings) == 1, result.stderr
    assert "2" in warnings[0]


def test_extra_columns_ignored_and_column_order_irrelevant(tmp_path):
    """Inputs: columns are read by header name; column order does not matter and extra
    columns are ignored. Level is normalised here too ('ERROR' -> 'error')."""
    result, dst = run_on(
        tmp_path,
        "payment declined,checkout-service,xyz,ERROR,2026-12-01T10:00:00Z",
        header="message,service,extra,level,timestamp",
    )
    assert_ok(result)
    rows = read_rows(dst)
    assert rows[0] == OUTPUT_HEADER
    assert rows[1:] == [["error", "checkout-service", "payment declined", "1", TS1, TS1]]


def test_header_only_input_gives_header_only_output(tmp_path):
    """Edge case: header only, no data rows -> output is the header only; exit 0."""
    result, dst = run_on(tmp_path)
    assert_ok(result)
    assert read_rows(dst) == [OUTPUT_HEADER]


def test_zero_byte_input_exits_2_and_writes_nothing(tmp_path):
    """Edge case: zero-byte input -> no output written; error on stderr; exit 2."""
    src = write_text(tmp_path / "empty.csv", "")
    dst = tmp_path / "out.csv"
    result = run_cli(src, dst)
    assert result.returncode == 2
    assert result.stderr.strip() != ""
    assert not dst.exists()


def test_header_missing_required_column_exits_2_and_writes_nothing(tmp_path):
    """Edge case: header missing a required column (here 'message') -> no output written;
    error on stderr; exit 2."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},error,checkout-service,boom",
        header="timestamp,level,service,msg",
    )
    assert result.returncode == 2
    assert result.stderr.strip() != ""
    assert not Path(dst).exists()


def test_missing_input_file_exits_2(tmp_path):
    """Edge case: input file missing -> error on stderr; exit 2."""
    result = run_cli(tmp_path / "does-not-exist.csv", tmp_path / "out.csv")
    assert result.returncode == 2
    assert result.stderr.strip() != ""


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0,
    reason="root can read mode-000 files, so the unreadable case cannot be produced",
)
def test_unreadable_input_file_exits_2(tmp_path):
    """Edge case: input file unreadable -> error on stderr; exit 2."""
    src = make_input(tmp_path, f"{TS1},error,checkout-service,boom")
    os.chmod(src, 0)
    try:
        result = run_cli(src, tmp_path / "out.csv")
    finally:
        os.chmod(src, 0o600)
    assert result.returncode == 2
    assert result.stderr.strip() != ""


def test_output_equal_to_input_is_refused_before_reading(tmp_path):
    """Edge case: output path equals input path -> refused; exit 2. The input file must
    be left untouched."""
    src = make_input(tmp_path, f"{TS1},error,checkout-service,boom")
    before = Path(src).read_bytes()
    result = run_cli(src, src)
    assert result.returncode == 2
    assert Path(src).read_bytes() == before


def test_quoted_fields_with_commas_newlines_and_quotes(tmp_path):
    """Edge case: quoted fields with embedded commas, newlines and doubled quotes are parsed
    correctly; the output is quoted by the csv module (the embedded comma forces quoting)."""
    result, dst = run_on(
        tmp_path,
        f'{TS1},error,checkout-service,"disk full, retrying',
        'node 3"',
        '2026-12-01T10:05:00Z,error,checkout-service,"disk full, retrying',
        'node 3"',
        '2026-12-01T10:06:00Z,warn,cart-api,"say ""hi"""',
    )
    assert_ok(result)
    rows = read_rows(dst)
    groups = data_by_key(rows)
    assert groups[("error", "checkout-service", "disk full, retrying node 3")][3] == "2"  # newline collapsed to one space (Normalisation: message)
    assert groups[("warn", "cart-api", 'say "hi"')][3] == "1"
    raw = Path(dst).read_text(encoding="utf-8")
    assert '"disk full, retrying' in raw


def test_utf8_text_is_preserved(tmp_path):
    """Inputs: UTF-8. Non-ASCII message text is read and written back unchanged."""
    result, dst = run_on(
        tmp_path,
        f"{TS1},error,identity-service,café réservé: höhe",
    )
    assert_ok(result)
    rows = read_rows(dst)
    assert rows[1] == ["error", "identity-service", "café réservé: höhe", "1", TS1, TS1]


def test_rows_sorted_by_count_desc_then_level_service_message_asc(tmp_path):
    """Outputs: rows sorted by count descending, then level, service, message ascending.
    The count-1 rows check that level is compared before service."""
    lines = [
        f"{TS1},warn,svc-a,a",
        f"{TS1},error,svc-a,x",
        f"{TS1},info,svc-b,m",
        f"{TS1},error,svc-z,zz",
        f"{TS1},error,svc-b,a",
        f"{TS1},info,svc-b,m",
        f"{TS1},error,svc-a,x",
        f"{TS1},error,svc-a,a",
        f"{TS1},info,svc-b,m",
        f"{TS1},error,svc-b,a",
        f"{TS1},error,svc-a,a",
    ]
    result, dst = run_on(tmp_path, *lines)
    assert_ok(result)
    rows = read_rows(dst)
    assert [r[:4] for r in rows[1:]] == [
        ["info", "svc-b", "m", "3"],
        ["error", "svc-a", "a", "2"],
        ["error", "svc-a", "x", "2"],
        ["error", "svc-b", "a", "2"],
        ["error", "svc-z", "zz", "1"],
        ["warn", "svc-a", "a", "1"],
    ]


def test_output_is_deterministic_regardless_of_input_order(tmp_path):
    """Outputs: the same input always gives the same bytes, and the row order does not
    depend on input order."""
    lines = [
        f"{TS1},error,checkout-service,boom",
        f"{TS2},warn,cart-api,slow",
        "2026-12-01T10:15:00+00:00,error,identity-service,denied",
        f"{TS1},error,checkout-service,boom",
    ]
    src_a = make_input(tmp_path, *lines, name="a.csv")
    src_b = make_input(tmp_path, *reversed(lines), name="b.csv")
    out1 = tmp_path / "o1.csv"
    out2 = tmp_path / "o2.csv"
    out3 = tmp_path / "o3.csv"
    assert_ok(run_cli(src_a, out1))
    assert_ok(run_cli(src_b, out2))
    assert_ok(run_cli(src_a, out3))
    assert out1.read_bytes() == out2.read_bytes() == out3.read_bytes()


def test_existing_output_file_is_overwritten(tmp_path):
    """Outputs: an existing output file is overwritten, so no stale content remains."""
    src = make_input(tmp_path, f"{TS1},error,checkout-service,boom")
    dst = tmp_path / "out.csv"
    dst.write_text("stale content that must go\n", encoding="utf-8")
    result = run_cli(src, dst)
    assert_ok(result)
    text = dst.read_text(encoding="utf-8")
    assert "stale" not in text
    assert read_rows(dst) == [OUTPUT_HEADER, ["error", "checkout-service", "boom", "1", TS1, TS1]]


def test_help_prints_usage_and_exits_0(tmp_path):
    """CLI: -h/--help prints usage and exits 0."""
    result = run_cli("-h")
    assert result.returncode == 0
    assert "usage" in result.stdout.lower()


@pytest.mark.parametrize("count", [0, 1, 3])
def test_wrong_number_of_positional_args_exits_2(tmp_path, count):
    """CLI: exactly two positional arguments; any other count is bad usage, exit 2."""
    args = [str(tmp_path / f"f{i}.csv") for i in range(count)]
    result = run_cli(*args)
    assert result.returncode == 2


def test_unknown_flag_exits_2(tmp_path):
    """CLI: no flags other than -h/--help and --min-count; an unknown flag is bad usage, exit 2."""
    src = make_input(tmp_path, f"{TS1},error,checkout-service,boom")
    result = run_cli("--verbose", src, tmp_path / "out.csv")
    assert result.returncode == 2


MIXED_LINES = [
    f"{TS1},warn,svc-a,a",
    f"{TS1},error,svc-a,x",
    f"{TS1},info,svc-b,m",
    f"{TS1},error,svc-z,zz",
    f"{TS1},error,svc-b,a",
    f"{TS1},info,svc-b,m",
    f"{TS1},error,svc-a,x",
    f"{TS1},error,svc-a,a",
    f"{TS1},info,svc-b,m",
    f"{TS1},error,svc-b,a",
    f"{TS1},error,svc-a,a",
]


def run_min(tmp_path, n, *lines):
    """Write an input CSV from inline lines, run the CLI with --min-count n, return (result, output path)."""
    src = make_input(tmp_path, *lines)
    dst = str(tmp_path / "out.csv")
    return run_cli("--min-count", n, src, dst), dst


def test_default_output_equals_min_count_1_output(tmp_path):
    """Default behaviour: with no flag, output is unchanged; --min-count 1 keeps every group
    (every count is >= 1), so the two outputs must be byte-identical."""
    src = make_input(tmp_path, *MIXED_LINES)
    default_out = tmp_path / "default.csv"
    min1_out = tmp_path / "min1.csv"
    assert_ok(run_cli(src, default_out))
    assert_ok(run_cli("--min-count", "1", src, min1_out))
    assert default_out.read_bytes() == min1_out.read_bytes()
    assert len(read_rows(default_out)) == 1 + 6  # all six groups present without the flag


def test_min_count_keeps_groups_at_or_above_n_with_count_unchanged(tmp_path):
    """Filter (--min-count): only groups with count >= N are written; a group whose count
    equals N is kept; the count column keeps the group's real count (not re-numbered)."""
    result, dst = run_min(
        tmp_path,
        "2",
        f"{TS1},error,checkout-service,a",
        f"{TS1},error,checkout-service,a",
        f"{TS1},error,checkout-service,a",
        f"{TS1},warn,cart-api,b",
        f"{TS1},warn,cart-api,b",
        f"{TS1},info,cart-api,c",
    )
    assert_ok(result)
    rows = read_rows(dst)
    assert rows == [
        OUTPUT_HEADER,
        ["error", "checkout-service", "a", "3", TS1, TS1],
        ["warn", "cart-api", "b", "2", TS1, TS1],
    ]


def test_min_count_applied_after_normalisation(tmp_path):
    """Filter (--min-count) runs after grouping: two raw rows that differ only in level case
    and whitespace form one group of count 2, which is kept at N=2; a single distinct row is dropped."""
    result, dst = run_min(
        tmp_path,
        "2",
        f"{TS1},ERROR,checkout-service,boom",
        f"{TS1},  error ,checkout-service,boom",
        f"{TS1},info,cart-api,solo",
    )
    assert_ok(result)
    assert read_rows(dst) == [
        OUTPUT_HEADER,
        ["error", "checkout-service", "boom", "2", TS1, TS1],
    ]


def test_min_count_larger_than_every_count_gives_header_only_exit_0(tmp_path):
    """Filter (--min-count): if every group is filtered out, output is the header only; exit 0."""
    result, dst = run_min(tmp_path, "1000", *MIXED_LINES)
    assert_ok(result)
    assert read_rows(dst) == [OUTPUT_HEADER]


def test_min_count_does_not_change_warnings(tmp_path):
    """Filter (--min-count): warnings are computed on all input rows, so a malformed-timestamp
    row and a short row in filtered-out groups still produce the same stderr as the run without
    the flag, with one warning each."""
    lines = [
        f"{TS1},error,checkout-service,boom",
        "yesterday,warn,cart-api,rare",
        f"{TS1},warn,cart-api",
    ]
    baseline, _ = run_on(tmp_path, *lines)
    filtered, dst = run_min(tmp_path, "2", *lines)
    assert_ok(baseline)
    assert_ok(filtered)
    assert filtered.stderr == baseline.stderr
    assert read_rows(dst) == [OUTPUT_HEADER]
    warnings = stderr_lines(filtered)
    assert len(warnings) == 2, filtered.stderr
    assert any("malformed" in w and w.split()[1] == "1" for w in warnings)
    assert any("skipped" in w and w.split()[1] == "1" for w in warnings)


def test_min_count_flag_position_independent(tmp_path):
    """CLI: --min-count may come before or after the two positional arguments; both give
    byte-identical output."""
    src = make_input(tmp_path, *MIXED_LINES)
    before = tmp_path / "before.csv"
    after = tmp_path / "after.csv"
    assert_ok(run_cli("--min-count", "2", src, before))
    assert_ok(run_cli(src, after, "--min-count", "2"))
    assert before.read_bytes() == after.read_bytes()


@pytest.mark.parametrize("bad", ["0", "-1", "1.5", "abc", "", "+2", "1e2"])
def test_min_count_invalid_value_exits_2_and_writes_nothing(tmp_path, bad):
    """CLI: --min-count N must be an integer >= 1. N < 1, a non-integer or an empty value is
    bad usage: error on stderr, exit 2, and no output written (a pre-existing output file keeps
    its bytes)."""
    src = make_input(tmp_path, f"{TS1},error,checkout-service,boom")
    dst = tmp_path / "out.csv"
    dst.write_text("keep me\n", encoding="utf-8")
    result = run_cli("--min-count", bad, src, dst)
    assert result.returncode == 2
    assert result.stderr.strip() != ""
    assert dst.read_text(encoding="utf-8") == "keep me\n"


def test_min_count_without_value_exits_2(tmp_path):
    """CLI: --min-count with no value is bad usage, exit 2."""
    src = make_input(tmp_path, f"{TS1},error,checkout-service,boom")
    dst = tmp_path / "out.csv"
    result = run_cli(src, dst, "--min-count")
    assert result.returncode == 2
    assert not dst.exists()
