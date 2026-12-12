"""Shared helpers. Tests run the CLI as a black box; expectations are literals derived from spec.md."""

import csv
import os
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_HEADER = ["level", "service", "message", "count", "first_seen", "last_seen"]
IN_HEADER = "timestamp,level,service,message"


def run_cli(*args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(
        [sys.executable, "-m", "src.logsum", *[str(a) for a in args]],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )


def read_rows(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.reader(fh))


@pytest.fixture
def make_input(tmp_path):
    """Write a synthetic input CSV: header line plus body lines (each ending in newline)."""

    def _make(body, header=IN_HEADER, name="in.csv"):
        path = tmp_path / name
        path.write_text(header + "\n" + body, encoding="utf-8", newline="")
        return path

    return _make


@pytest.fixture
def out_path(tmp_path):
    return tmp_path / "out.csv"
