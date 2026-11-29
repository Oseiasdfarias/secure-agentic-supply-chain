# M0 · 06 — Engineering foundation: Clean Architecture workspace and quality gates

- **Date:** 2026-11-29
- **Commits:** `99ad58f..` (design + plan, refactor, tests, quality gates, CI)
- **Lab challenge:** —

## Context
Before writing the first service (M1), the author wanted the code to show two things: that it is **readable and easy to maintain**, and that its **architecture was thought through**. The existing code was small and flat:
- `src/security/pii/br_ids.py` both validated and generated identifiers;
- `data/generate.py` was a single ~100-line function;
- there was no lint, type checking or CI.

## What was built
- An **engineering design** ([spec](../../superpowers/specs/2026-11-29-engineering-architecture-design.md), pt-BR) and ADRs [0002](../../adr/0002-clean-architecture-workspace.md) and [0003](../../adr/0003-quality-gates-definition-of-done.md).
- A **uv workspace** under one import namespace, `supplychain` (PEP 420):
  - `packages/domain`: identifier value objects `Cpf`, `Cnpj` (numeric and alphanumeric), `Cnh` and `Plate`;
  - `tools/datagen`: the synthetic-data generator, split into `identifiers`, `tables` (one builder per table), `writer` and `__main__`.
- **Quality gates:**
  - ruff (lint and format);
  - `mypy --strict`;
  - **import-linter** contracts;
  - pre-commit with gitleaks;
  - a GitHub Actions workflow running `make lint`, `make typecheck` and `make test` with `CI=true`, plus its badge in the README.

## How it works
- **Value objects are valid by construction.**
  - A frozen dataclass base, `_Identifier`, implements `parse`, `is_valid` and validation in `__post_init__` as a *template method*.
  - Each subclass only provides `_normalise` (which textual forms are accepted) and `_valid_normalised` (the check-digit rules).
  - `Cpf("123")` raises, and so does `Cpf.parse("(52) 99822-4725")`.
  - Errors say `invalid CPF` and never echo the value.
- **Construction vs detection:** the VOs validate a value that is *meant* to be an identifier. Finding identifiers in free text is left to the M3 detectors, which will confirm candidates with `X.is_valid`.
- **The generator refactor is provably behaviour-preserving.** Every builder keeps the exact order of Faker and `rng` calls, and the committed `data/generated/*.jsonl` files are compared byte for byte (`git diff --exit-code` after `make data`).
- **Architecture rules are executable.** A contract states that `supplychain.domain` must not import `faker` or `supplychain.datagen`. To prove the rule bites, a temporary `import faker` was added to the domain: `lint-imports` reported **BROKEN** and named the offending line, and the import was then reverted.

## Decisions
| Decision | Alternatives | Why |
|---|---|---|
| Clean Architecture per service + shared core (workspace) | One layered package; feature slices | Explicit boundaries, small per-service dependencies, matches the deployment. |
| `packages/security` not created yet | Empty skeleton now | No empty layers. It is born in M3 with real code. |
| Template-method base class for the VOs | Four independent classes | Shared parse/validate behaviour without duplication. Each VO keeps only its own rules. |
| `cnh_check_digits` public in the domain | Duplicate it in datagen | The generator needs it to build valid CNHs, and the algorithm has a single home. |
| `InvalidIdentifierError` (renamed) | `InvalidIdentifier` (as in the spec) | Python exception naming (ruff N818). |
| Rule exceptions in `pyproject.toml` with comments | Inline `# noqa` | Exceptions are visible and explained (e.g. a seeded PRNG is the point of a test-data generator). |

## Problems and fixes
- **The editable install had no `.pth`.** The first `uv sync` ran before `src/` existed. Fixed with `--reinstall-package`. For future members, create `src/` before syncing.
- **ruff reformatted a Python block inside a Markdown plan**, so `docs/` was excluded from ruff.
- **The trailing-whitespace hook rewrote the vendored `elk.bundled.js`.** The change was reverted and `docs/diagrams/vendor/` excluded.
- **Deleting `src/` would break the old generator and the KB test** until `datagen` existed, so Tasks 1 and 2 were committed together to keep every commit green.

## Verification
- `make check` is green: ruff, format, 1 architecture contract kept, mypy strict on 8 source files, 69 tests.
- gitleaks finds nothing in the history or the working tree, while it *does* flag a planted AWS key, so the allowlist doesn't hide real leaks.
- The render test now skips locally without Chrome but fails in CI (`test_render_requires_browser_in_ci`).

## Files
- `pyproject.toml` (workspace and tool configuration)
- `packages/domain/`, `tools/datagen/`
- `.pre-commit-config.yaml`, `.gitleaks.toml`, `.github/workflows/ci.yml`
- `Makefile` (`check`, `lint`, `fmt`, `typecheck`, `test`, `data`, `diagrams`)
- `docs/adr/0002-…`, `docs/adr/0003-…`

## For the docs site
- **"Architecture rules as tests"** is the highlight: show the import-linter contract and the BROKEN output from the deliberate violation.
- A small diagram of the workspace (packages → services) with the allowed dependency arrows.
- The "valid by construction" value-object idea, with `Cpf.parse` examples.

## Next
M1: the first service, `services/tools-gateway` (MCP server over the synthetic data), and a minimal orchestrator. Layer and independence contracts are added as the services appear.
