# CLAUDE.md — logsum-sandbox

## Project context
- Tiny CLI that summarises synthetic `events.csv` logs into a counted summary CSV.
- Input columns: `timestamp`, `level`, `service`, `message`.
- `service` values follow Meridian (Case A): `checkout-service`, `cart-api`,
  `identity-service`, `inventory-api`.
- Training sandbox. Synthetic data only: no production logs, names, emails, tokens.

## Conventions
- Code in `src/`, tests in `tests/`, data in `data/`.
- Python 3.11. No new top-level files outside these folders (except this file, `spec.md`, `.gitignore`).
- Keep stack detail out of this file; it lives in `spec.md`.

## Utilities to prefer
- Python 3.11 standard library (`csv`, `argparse`).
- `ruff` for lint, `pytest` for tests.
- No pandas, no third-party CSV libraries.

## Escalation gates
- Stop and ask before adding any dependency.
- Synthetic data only; stop if a file looks like real data.
- Never overwrite `spec.md` after sign-off without asking.
