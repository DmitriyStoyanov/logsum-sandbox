"""CLI contract: arguments, exit codes, and refusal cases from spec.md."""

import pytest
from conftest import OUT_HEADER, read_rows, run_cli

GOOD_BODY = "2026-12-01T10:00:00Z,info,cart-api,ok\n"


def test_help_prints_usage_and_exits_zero():
    r = run_cli("-h")
    assert r.returncode == 0
    assert "usage" in r.stdout.lower()


def test_one_positional_is_usage_error(make_input, out_path):
    inp = make_input(GOOD_BODY)
    r = run_cli(inp)
    assert r.returncode == 2
    assert not out_path.exists()


def test_three_positionals_is_usage_error(make_input, out_path):
    inp = make_input(GOOD_BODY)
    r = run_cli(inp, out_path, "extra.csv")
    assert r.returncode == 2
    assert not out_path.exists()


def test_unknown_flag_is_usage_error(make_input, out_path):
    inp = make_input(GOOD_BODY)
    r = run_cli("--verbose", inp, out_path)
    assert r.returncode == 2
    assert not out_path.exists()


@pytest.mark.parametrize("value", ["0", "-1", "abc", "1.5"])
def test_min_count_invalid_value_is_usage_error(make_input, out_path, value):
    inp = make_input(GOOD_BODY)
    r = run_cli("--min-count", value, inp, out_path)
    assert r.returncode == 2
    assert not out_path.exists()


def test_min_count_missing_value_is_usage_error(make_input, out_path):
    inp = make_input(GOOD_BODY)
    r = run_cli(inp, out_path, "--min-count")
    assert r.returncode == 2
    assert not out_path.exists()


def test_missing_input_file_is_error(tmp_path, out_path):
    r = run_cli(tmp_path / "nope.csv", out_path)
    assert r.returncode == 2
    assert not out_path.exists()


def test_unreadable_input_is_error(tmp_path, out_path):
    # A directory cannot be read as a file; stands in for an unreadable input.
    r = run_cli(tmp_path, out_path)
    assert r.returncode == 2
    assert not out_path.exists()


def test_zero_byte_input_is_error(tmp_path, out_path):
    empty = tmp_path / "empty.csv"
    empty.write_bytes(b"")
    r = run_cli(empty, out_path)
    assert r.returncode == 2
    assert r.stderr.strip() != ""
    assert not out_path.exists()


@pytest.mark.parametrize("header", ["timestamp,level,service", "timestamp,level,message", "level,service,message"])
def test_missing_required_column_is_error(tmp_path, out_path, header):
    inp = tmp_path / "in.csv"
    inp.write_text(header + "\n2026-12-01T10:00:00Z,info,cart-api\n", encoding="utf-8")
    r = run_cli(inp, out_path)
    assert r.returncode == 2
    assert r.stderr.strip() != ""
    assert not out_path.exists()


def test_output_path_equal_to_input_is_refused_before_reading(make_input):
    inp = make_input(GOOD_BODY)
    before = inp.read_bytes()
    r = run_cli(inp, inp)
    assert r.returncode == 2
    assert inp.read_bytes() == before


def test_header_only_input_gives_header_only_output(make_input, out_path):
    inp = make_input("")
    r = run_cli(inp, out_path)
    assert r.returncode == 0
    assert read_rows(out_path) == [OUT_HEADER]


def test_existing_output_is_overwritten(make_input, out_path):
    out_path.write_text("stale junk\n", encoding="utf-8")
    inp = make_input(GOOD_BODY)
    r = run_cli(inp, out_path)
    assert r.returncode == 0
    assert read_rows(out_path) == [OUT_HEADER, ["info", "cart-api", "ok", "1", "2026-12-01T10:00:00Z", "2026-12-01T10:00:00Z"]]


def test_output_header_is_exact(make_input, out_path):
    inp = make_input(GOOD_BODY)
    assert run_cli(inp, out_path).returncode == 0
    assert out_path.read_text(encoding="utf-8").splitlines()[0] == "level,service,message,count,first_seen,last_seen"


def test_input_header_is_read_by_name_not_position(make_input, out_path):
    inp = make_input("cart-api,extra,info,2026-12-01T10:00:00Z,ok\n", header="service,extra,level,timestamp,message")
    r = run_cli(inp, out_path)
    assert r.returncode == 0
    assert read_rows(out_path)[1][:3] == ["info", "cart-api", "ok"]
