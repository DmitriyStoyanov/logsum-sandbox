# Provenance: logsum replay (spec -> CI)

Branch: `agent-replay-5w9` (local only, never pushed). Spec: `spec.md`, signed off 12.12.2026, not edited.
All data is synthetic (`data/sample_events.csv`). No real or production logs were used.

## Commits (in order)

| SHA | Step |
|---|---|
| 18b3a5c | Base: spec, CLAUDE.md, .gitignore |
| 9618fbc | Tests written from spec.md, run red (40 failing, no implementation yet) |
| 5ac4f7a | Implementation (`src/logsum.py`, `src/__init__.py`), plus one test-row fix |
| e54b3bd | Sample data (`data/sample_events.csv`), `.scratch/` gitignored |
| 85a5c63 | CI workflow (`.github/workflows/ci.yml`) |
| c1aecc5 | Refactor: split I/O from pure grouping and output |
| (this commit) | This note |

## Environment and tooling

- Python 3.11 is NOT installed here. All local runs used `/tmp/logsum-venv/bin/python` = **Python 3.12.7**.
- ruff **0.17.7**, pytest **9.2.0** (venv, unpinned there). CI pins these inline (`ci.yml`) and declares Python 3.11.
- **CI on Python 3.11 is unverified.** The workflow has not been run on a runner; no YAML parser is in the venv, so the YAML syntax is also unvalidated.
- `PYTHONDONTWRITEBYTECODE=1` on every run; `-p no:cacheprovider` for pytest; `--no-cache` for ruff. No caches written to the repo.
- Nothing was pushed. Nothing outside `/tmp/logsum-replay` was read or written.

## Verification results (at c1aecc5)

- `pytest -q`: 40 passed.
- `ruff check .`: all checks passed.
- CI steps replayed locally: lint OK, tests OK, smoke run OK (exit 0, header check OK).
- Refactor golden check: 153 CLI runs (sample + 50 seeded synthetic corpora, each at `--min-count` none, 2, 4). Each run's stdout, stderr, exit code and output bytes hashed. Hash file SHA-256 is `95855cfd...ae93` for both before and after: identical.
- Harness (`.scratch/golden.py`) is not committed. It is a local, gitignored tool.

## Time spent (approximate, wall clock between own tool calls)

- Plan (read-only): not recorded here; delivered earlier.
- Base commit: about 1 min, including one commit-identity fix (see mistakes).
- Tests from spec and red run: about 1 min.
- Implementation, first green run, lint fixes: about 1.5 min.
- Sample data: about 0.5 min.
- CI: about 0.5 min.
- Golden baseline, refactor, golden compare: about 1.5 min.
- Provenance: about 1 min.

## What went wrong or had to be redone (honest)

1. Base commit used a made-up placeholder email. Amended to the configured identity (`--reset-author`). The base SHA above is the amended one.
2. A shuffle test wrote its output to the same path as its input. Caught on review before running; fixed.
3. The first red run showed 40 failures, as intended. The `exit=0` I printed during that step came from `tail`, not pytest. No pass was claimed from it.
4. One test row (`bad-time,error,cart-api,boom`) pushed the `boom` group to count 2, so the `--min-count 2` filter kept it. That was a bug in my test, not in the implementation. Fixed in the implementation commit (5ac4f7a), using a separate `rare` group. This means the "red then green" history is not purely red-only: the impl commit also carries one test correction. Disclosed here.
5. Ruff (default rules, no config file) flagged `PLW1510`, `I001`, `F401` in tests and `UP017`, `BLE001` in src. Fixed. `BLE001` is kept with a `noqa`, because the spec requires exit 1 for any unexpected error.
6. `ruff format --check` would reformat 5 files. Not applied and not in CI: the plan covers `ruff check` only. Known gap.

## Deviations from the plan

- Plan step S3 said the core would be pure functions from the start. The implementation (5ac4f7a) kept grouping inside the read loop. The refactor (c1aecc5) then split it into `read_records` (I/O) plus pure `aggregate` and `build_rows`. The refactor is therefore a real change, not a cosmetic one.
- Golden proof covers exit-0 paths only. Error paths (exit 2) are covered by the test suite, not by the golden hashes.
- No randomized or oracle-based test was written. Tests are literal expectations.
- Commits: one per step, plus a base commit for the inputs (CLAUDE.md, spec.md, .gitignore). Not in the requested list.

## Assumptions (spec does not decide; my choices)

- A4 Input decoding is `utf-8-sig`, so a leading BOM is tolerated. Timestamps are parsed with `datetime.fromisoformat`, so fractional seconds are accepted and a date-only value is read as midnight UTC. The raw text written to `first_seen`/`last_seen` is the unstripped source value.
- A5 Output is written only after the whole input has been read and validated. An existing output file is left untouched on any input error.
- A6 Non-UTF-8 input gives exit 2. Output-write failures (OSError) also give exit 2 (not in the spec).
- A7 Fields beyond the header count are ignored. A row with more fields than the header is kept.
- A8 If two valid timestamps are the same instant but written differently, the first occurrence in file order supplies the raw text.
- A9 Header names are matched after stripping surrounding whitespace, case-sensitively. For duplicate names the first column wins.
- A10 The same-path check compares `Path.resolve()` results. Symlinks are resolved; hard links are not detected.
- A11 Commits are local, one per step, on `agent-replay-5w9`.
- A12 Fully blank lines are ignored silently; they are not counted as short rows.
- A13 Output line endings are `\n`, not CRLF.
- Message whitespace collapse uses `str.split()`, so Unicode whitespace also collapses. Sorting is by Python string order, not locale order.
- Warning wording is mine. Tests check only that a count and a keyword appear.
- Unexpected exceptions exit 1 with a message on stderr.
- An empty level becomes `unknown`, and a literal `unknown` merges with it.

## Gaps

- CI on Python 3.11 is unverified; the local runs used 3.12.7.
- Workflow YAML is not parsed by any tool here.
- `ruff format` is not enforced.
- Golden hashes do not cover error exits.
