# CI notes — K 5.W.5 (local fallback)

Status: DRAFT (write mode). Sections 'Local run' below were first written before any GitHub run;
see 'Real CI run' at the end for what GitHub actually did. Original note: not a GitHub run: this sandbox has no remote and no `gh`, so there is
no PR and no CI link. The workflow file is written but has never executed on GitHub Actions.
The red-then-green recovery below was run locally with the exact commands the workflow uses
(kata fallback, `modules/500-eng/500-wide-katas.md`, K 5.W.5 "Tools, cost, and access").

## Workflow

`.github/workflows/ci.yml` (20 lines): trigger `push` + `pull_request`, Python 3.11,
`pip install ruff pytest`, then `ruff check .` and `pytest -v`. No secrets, no Docker.

## Environment of the local run

- Python 3.12.7 locally (workflow pins 3.11), ruff 0.17.7, pytest, in `/tmp/logsum-venv`.
- ruff with no config file (none exists in the repo) = ruff's built-in default rule set for that version.

## Run 1 — RED (before the fix)

- `ruff check .` -> exit 1, 5 findings
- `pytest -v` -> 31 passed

| # | Rule | Where | Verdict: code, test, or workflow? |
|---|------|-------|-----------------------------------|
| 1 | UP017 `timezone.utc` -> `datetime.UTC` | src/logsum.py:30 | code, style only; `UTC` exists since 3.11 = CI version |
| 2 | BLE001 blind `except Exception` | src/logsum.py:131 | code, but intentional: spec says exit 1 for any unexpected error |
| 3 | PLW1510 `subprocess.run` without `check` | tests/test_logsum.py:26 | test, style only |
| 4 | F541 f-string without placeholders | tests/test_logsum.py:392 | test, style only |
| 5 | F541 same | tests/test_logsum.py:394 | test, style only |

Workflow itself was not the problem. The tests were green, so no behaviour bug: lint was the gate that caught this.

## Fix (no test deleted, no rule disabled globally)

- #1: `from datetime import UTC, datetime`; `tzinfo=UTC`.
- #2: kept the broad except (spec requires it); added `# noqa: BLE001` on that line with the reason next to it.
- #3: added `check=False` (behaviour unchanged: tests read return codes themselves).
- #4, #5: removed the `f` prefix.

## Run 2 — GREEN (after the fix)

- `ruff check .` -> "All checks passed!", exit 0
- `pytest -v` -> 31 passed
- `python -m src.logsum data/sample_events.csv /tmp/out.csv` output identical to `data/summary.csv`

## Open / not verified

- Never run on GitHub Actions. To close the kata properly: create a GitHub repo, push `kata-5w5-ci`, open a PR, confirm the run.
- `pip install ruff` is unpinned: a new ruff release can turn CI red with no code change (that is what happened here, rules differ by version). Pin it (e.g. `ruff==0.17.7`) or add a `[tool.ruff]` config - your call, not done.
- 3.11 vs 3.12: only checked on 3.12.
- Fixes were chosen by the tutor; the diff is not yet reviewed by you.
- `.codemie/` is untracked noise in the sandbox; not touched.

## Real CI run (PR #1, github.com/DmitriyStoyanov/logsum-sandbox/pull/1)

- Runs 48991995644 (push) and 48992103496 (pull_request): both FAILED.
- `ruff check .` -> "All checks passed!" (lint fix from the local run held).
- `pytest -v` -> 31 failed, all `FileNotFoundError: '/home/runner/git/logsum-sandbox'`.
- Diagnosis: TEST bug, not code, not workflow. `tests/test_logsum.py:17` hardcoded
  `REPO = ~/git/logsum-sandbox`, so every subprocess call used a cwd that exists only on the author's machine.
- Why the local "green" was a false green: the checkout lived at exactly that path. The fresh-subagent
  test writer (K 5.W.4) never ran anywhere else, and I did not either. The server-side gate caught what
  the local one could not - the point of this kata.
- Fix (test side only): `REPO = str(Path(__file__).resolve().parent.parent)`. Verified: ruff clean, 31 passed
  in a copy at another path with `HOME=/nonexistent`. NOT yet pushed - waiting for the learner.
- Still open: green run on GitHub after the push; ruff unpinned; Python 3.11 vs local 3.12.
