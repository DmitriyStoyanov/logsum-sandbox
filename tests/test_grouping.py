"""Normalisation and grouping rules (spec.md: Normalisation rules, Grouping rule)."""

from conftest import OUT_HEADER, read_rows, run_cli


def test_level_and_message_normalised_and_service_case_kept(make_input, out_path):
    body = (
        "2026-12-01T10:00:00Z, ERROR ,checkout-service,  payment   failed \n"
        "2026-12-01T10:01:00Z,error,checkout-service,payment failed\n"
        "2026-12-01T10:02:00Z,error,Checkout-Service,payment failed\n"
        "2026-12-01T10:03:00Z,error,checkout-service,payment failed 17\n"
        "2026-12-01T10:04:00Z,error,checkout-service,Payment Failed\n"
    )
    inp = make_input(body)
    assert run_cli(inp, out_path).returncode == 0
    assert read_rows(out_path) == [
        OUT_HEADER,
        ["error", "checkout-service", "payment failed", "2", "2026-12-01T10:00:00Z", "2026-12-01T10:01:00Z"],
        ["error", "Checkout-Service", "payment failed", "1", "2026-12-01T10:02:00Z", "2026-12-01T10:02:00Z"],
        ["error", "checkout-service", "Payment Failed", "1", "2026-12-01T10:04:00Z", "2026-12-01T10:04:00Z"],
        ["error", "checkout-service", "payment failed 17", "1", "2026-12-01T10:03:00Z", "2026-12-01T10:03:00Z"],
    ]


def test_digits_are_not_masked(make_input, out_path):
    body = "2026-12-01T10:00:00Z,error,cart-api,order 17 failed\n2026-12-01T10:01:00Z,error,cart-api,order 18 failed\n"
    inp = make_input(body)
    assert run_cli(inp, out_path).returncode == 0
    rows = read_rows(out_path)[1:]
    assert len(rows) == 2
    assert {r[2] for r in rows} == {"order 17 failed", "order 18 failed"}
    assert all(r[3] == "1" for r in rows)


def test_service_whitespace_stripped_for_grouping(make_input, out_path):
    body = "2026-12-01T10:00:00Z,info,  cart-api ,ok\n2026-12-01T10:01:00Z,info,cart-api,ok\n"
    inp = make_input(body)
    assert run_cli(inp, out_path).returncode == 0
    rows = read_rows(out_path)[1:]
    assert rows == [["info", "cart-api", "ok", "2", "2026-12-01T10:00:00Z", "2026-12-01T10:01:00Z"]]
