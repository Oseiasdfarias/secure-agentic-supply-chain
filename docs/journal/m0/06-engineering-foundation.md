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
- gitleaks finds nothing in the history or the working tree, and it *does* flag a planted AWS key. A first version had a broad path allowlist (`tests/`, `data/kb/`); the final review showed that the planted key lay outside those paths, so the check proved nothing about them. A scan with **no allowlist at all** also came back clean, so the allowlist was removed (see "Review fixes" below).
- The render test now skips locally without Chrome but fails in CI (`test_render_requires_browser_in_ci`).

## Review fixes
An independent review of the whole foundation found no Critical issues. These were fixed, each one under a test that failed first:
- **Non-ASCII digits were accepted.** Python's `\d` matches any Unicode digit, so `Cpf.parse("١٢٣٤٥٦٧٨٩09")` passed, the check digits working out by accident. Every pattern now uses `[0-9]` (`test_rejects_non_ascii_digits`). This matters for M3: detectors must not be dodged with look-alike digits.
- **The domain-purity rule only banned `faker`.** The contract now lists every framework the spec names. An **allow-list test**, `test_purity.py`, parses the domain's imports and accepts only the stdlib and `supplychain.domain`. A temporary `import pydantic` made it fail.
- **`repr` leaked the value:** `Cpf(value='52998224725')` would show up in tracebacks and logs. Value objects now print `Cpf(***25)` (`test_repr_does_not_expose_the_value`).
- **Re-graded from minor:**
  - the gitleaks path allowlist was removed;
  - CI gained a full-history **gitleaks** job;
  - CI now uses `uv sync --locked`, which fails on a stale lockfile;
  - the actions were bumped to Node 24 versions (checkout v7, setup-uv v10);
  - concurrency and timeouts were added.
- **Deferred minors:**
  - root tests are not type-checked;
  - the template hooks are not abstract (`__init_subclass__` check);
  - `_W1` should be a tuple;
  - the inner regexes should be precompiled;
  - public VO methods lack docstrings;
  - `_Context.unique` could be a function;
  - the JSONL stores formatted CPFs while the VO normalises to digits (to document before M1 reads it);
  - there are unneeded ruff ignores (`PLC0415`, `scripts/**`);
  - ADR 0003 mentions `services/*` for mypy before services exist.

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
