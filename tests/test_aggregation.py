"""Aggregation rules (spec.md: Aggregation) and timestamp warning behaviour."""

from conftest import OUT_HEADER, read_rows, run_cli


def test_first_and_last_compared_as_instants_and_raw_strings_kept(make_input, out_path):
    # Instants: 10:00Z, 09:30Z, 10:30Z, 08:45Z (naive = UTC). String order would pick the wrong last.
    body = (
        "2026-12-01T12:00:00+02:00,info,cart-api,ok\n"
        "2026-12-01T09:30:00Z,info,cart-api,ok\n"
        "2026-12-01T10:30:00+00:00,info,cart-api,ok\n"
        "2026-12-01T08:45:00,info,cart-api,ok\n"
    )
    inp = make_input(body)
    assert run_cli(inp, out_path).returncode == 0
    assert read_rows(out_path) == [
        OUT_HEADER,
        ["info", "cart-api", "ok", "4", "2026-12-01T08:45:00", "2026-12-01T10:30:00+00:00"],
    ]


def test_count_includes_malformed_timestamp_rows_and_warns_once(make_input, out_path):
    body = (
        "2026-12-01T10:00:00Z,info,cart-api,ok\n"
        "not-a-time,info,cart-api,ok\n"
        ",info,cart-api,ok\n"
    )
    inp = make_input(body)
    r = run_cli(inp, out_path)
    assert r.returncode == 0
    assert read_rows(out_path)[1] == ["info", "cart-api", "ok", "3", "2026-12-01T10:00:00Z", "2026-12-01T10:00:00Z"]
    warnings = [line for line in r.stderr.splitlines() if line.strip()]
    assert len(warnings) == 1
    assert "timestamp" in warnings[0]
    assert "2" in warnings[0]


def test_group_without_any_valid_timestamp_has_empty_first_and_last(make_input, out_path):
    inp = make_input("garbage,warn,inventory-api,low stock\n,warn,inventory-api,low stock\n")
    r = run_cli(inp, out_path)
    assert r.returncode == 0
    assert read_rows(out_path)[1] == ["warn", "inventory-api", "low stock", "2", "", ""]


def test_equal_instants_with_different_text_keep_first_occurrence_text(make_input, out_path):
    # Same instant written two ways. Assumption A8: first occurrence in file order supplies the text.
    body = "2026-12-01T12:00:00+02:00,info,cart-api,tie\n2026-12-01T10:00:00Z,info,cart-api,tie\n"
    inp = make_input(body)
    assert run_cli(inp, out_path).returncode == 0
    assert read_rows(out_path)[1] == ["info", "cart-api", "tie", "2", "2026-12-01T12:00:00+02:00", "2026-12-01T12:00:00+02:00"]
