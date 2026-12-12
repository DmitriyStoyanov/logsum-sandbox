"""--min-count filter (spec.md: CLI) and deterministic ordering (spec.md: Outputs)."""

from conftest import OUT_HEADER, read_rows, run_cli

BODY = (
    "2026-12-01T10:00:00Z,info,cart-api,ok\n"
    "2026-12-01T10:01:00Z,info,cart-api,ok\n"
    "2026-12-01T10:02:00Z,info,cart-api,ok\n"
    "2026-12-01T10:03:00Z,warn,cart-api,slow\n"
    "2026-12-01T10:04:00Z,warn,cart-api,slow\n"
    "2026-12-01T10:05:00Z,error,cart-api,boom\n"
)


def test_no_flag_outputs_all_groups(make_input, out_path):
    assert run_cli(make_input(BODY), out_path).returncode == 0
    assert len(read_rows(out_path)) == 4


def test_min_count_one_equals_no_flag(make_input, out_path, tmp_path):
    inp = make_input(BODY)
    plain = tmp_path / "plain.csv"
    assert run_cli(inp, plain).returncode == 0
    assert run_cli("--min-count", "1", inp, out_path).returncode == 0
    assert out_path.read_bytes() == plain.read_bytes()


def test_min_count_filters_after_grouping_and_keeps_count_column(make_input, out_path):
    assert run_cli("--min-count", "2", make_input(BODY), out_path).returncode == 0
    assert read_rows(out_path) == [
        OUT_HEADER,
        ["info", "cart-api", "ok", "3", "2026-12-01T10:00:00Z", "2026-12-01T10:02:00Z"],
        ["warn", "cart-api", "slow", "2", "2026-12-01T10:03:00Z", "2026-12-01T10:04:00Z"],
    ]


def test_min_count_no_group_passes_gives_header_only_exit_zero(make_input, out_path):
    r = run_cli("--min-count", "99", make_input(BODY), out_path)
    assert r.returncode == 0
    assert read_rows(out_path) == [OUT_HEADER]


def test_warnings_still_computed_on_all_rows_when_filtered(make_input, out_path):
    body = BODY + "bad-time,error,cart-api,boom\nshort,row\n"
    r = run_cli("--min-count", "2", make_input(body), out_path)
    assert r.returncode == 0
    stderr = r.stderr
    assert "timestamp" in stderr and "1" in stderr
    assert "skipped" in stderr.lower() or "fewer" in stderr.lower() or "short" in stderr.lower()
    # The filtered-out "boom" group is absent from the output.
    assert all(row[2] != "boom" for row in read_rows(out_path)[1:])


def test_rows_sorted_by_count_desc_then_level_service_message_asc(make_input, out_path):
    body = (
        "2026-12-01T10:00:00Z,warn,cart-api,b\n"
        "2026-12-01T10:00:01Z,info,cart-api,a\n"
        "2026-12-01T10:00:02Z,info,cart-api,a\n"
        "2026-12-01T10:00:03Z,error,identity-service,z\n"
        "2026-12-01T10:00:04Z,error,cart-api,z\n"
    )
    assert run_cli(make_input(body), out_path).returncode == 0
    keys = [(r[0], r[1], r[2], r[3]) for r in read_rows(out_path)[1:]]
    assert keys == [
        ("info", "cart-api", "a", "2"),
        ("error", "cart-api", "z", "1"),
        ("error", "identity-service", "z", "1"),
        ("warn", "cart-api", "b", "1"),
    ]


def test_same_input_gives_same_bytes_and_shuffled_rows_give_same_output(make_input, tmp_path):
    lines = BODY.splitlines(keepends=True)
    first_in = make_input(BODY, name="first_in.csv")
    rerun_in = make_input(BODY, name="rerun_in.csv")
    shuffled_in = make_input("".join(reversed(lines)), name="shuffled_in.csv")
    first_out = tmp_path / "first_out.csv"
    rerun_out = tmp_path / "rerun_out.csv"
    shuffled_out = tmp_path / "shuffled_out.csv"
    assert run_cli(first_in, first_out).returncode == 0
    assert run_cli(rerun_in, rerun_out).returncode == 0
    assert run_cli(shuffled_in, shuffled_out).returncode == 0
    assert first_out.read_bytes() == rerun_out.read_bytes()
    assert first_out.read_bytes() == shuffled_out.read_bytes()
