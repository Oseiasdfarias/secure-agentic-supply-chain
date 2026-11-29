# ADR 0003 — Quality gates and definition of done

- **Status:** accepted · 2026-11-29

## Decision
**Gates:** `make check` runs the same gates locally and in GitHub Actions:
- `ruff check` with rules `E,F,W,I,B,UP,SIM,N,S,PL,RUF,PT`, line length 110;
- `ruff format --check`;
- `lint-imports` (the architecture contracts);
- `mypy --strict` on `packages/*`, `services/*` and `tools/*`;
- `pytest`.

**pre-commit** runs ruff, ruff-format, gitleaks (secret scanning, with an allowlist only for deliberately fake test data) and basic hygiene hooks.

**Definition of done** for every step:
1. a written plan;
2. tests written first and seen failing;
3. `make check` green;
4. an independent review at the end of each milestone, with Important findings fixed under a test;
5. an ADR for each new architectural decision;
6. a **journal entry** in the same change set;
7. push to `develop` with CI green.

## Consequences
- Quality problems surface at commit time instead of review time.
- Rule exceptions live in `pyproject.toml` with a comment explaining why, never as unexplained `# noqa`.
