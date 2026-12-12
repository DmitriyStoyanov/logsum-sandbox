"""Edge-case table from spec.md, one behaviour per test."""

from conftest import OUT_HEADER, read_rows, run_cli


def test_blank_level_becomes_unknown_and_merges_with_literal_unknown(make_input, out_path):
    body = "2026-12-01T10:00:00Z,   ,cart-api,msg\n2026-12-01T10:01:00Z,unknown,cart-api,msg\n"
    inp = make_input(body)
    assert run_cli(inp, out_path).returncode == 0
    assert read_rows(out_path)[1:] == [["unknown", "cart-api", "msg", "2", "2026-12-01T10:00:00Z", "2026-12-01T10:01:00Z"]]


def test_empty_service_is_kept_as_part_of_key(make_input, out_path):
    inp = make_input("2026-12-01T10:00:00Z,info,,msg\n")
    assert run_cli(inp, out_path).returncode == 0
    assert read_rows(out_path)[1] == ["info", "", "msg", "1", "2026-12-01T10:00:00Z", "2026-12-01T10:00:00Z"]


def test_empty_message_is_kept_as_part_of_key(make_input, out_path):
    inp = make_input("2026-12-01T10:00:00Z,info,cart-api,\n")
    assert run_cli(inp, out_path).returncode == 0
    assert read_rows(out_path)[1] == ["info", "cart-api", "", "1", "2026-12-01T10:00:00Z", "2026-12-01T10:00:00Z"]


def test_short_rows_are_skipped_with_one_warning_giving_count(make_input, out_path):
    body = (
        "2026-12-01T10:00:00Z,info,cart-api,ok\n"
        "2026-12-01T10:00:00Z,info,cart-api\n"
        "2026-12-01T10:00:00Z,info\n"
    )
    inp = make_input(body)
    r = run_cli(inp, out_path)
    assert r.returncode == 0
    assert read_rows(out_path) == [OUT_HEADER, ["info", "cart-api", "ok", "1", "2026-12-01T10:00:00Z", "2026-12-01T10:00:00Z"]]
    warnings = [line for line in r.stderr.splitlines() if line.strip()]
    assert len(warnings) == 1
    assert "2" in warnings[0]


def test_quoted_commas_and_newlines_round_trip(make_input, out_path):
    body = (
        '2026-12-01T10:00:00Z,error,checkout-service,"payment, failed"\n'
        '2026-12-01T10:01:00Z,error,checkout-service,"line one\nline two"\n'
    )
    inp = make_input(body)
    assert run_cli(inp, out_path).returncode == 0
    rows = read_rows(out_path)
    assert rows[0] == OUT_HEADER
    messages = sorted(r[2] for r in rows[1:])
    assert messages == ["line one line two", "payment, failed"]


def test_extra_columns_are_ignored(make_input, out_path):
    inp = make_input("2026-12-01T10:00:00Z,info,cart-api,ok,extra-value\n", header="timestamp,level,service,message,trace")
    assert run_cli(inp, out_path).returncode == 0
    assert read_rows(out_path)[1] == ["info", "cart-api", "ok", "1", "2026-12-01T10:00:00Z", "2026-12-01T10:00:00Z"]
