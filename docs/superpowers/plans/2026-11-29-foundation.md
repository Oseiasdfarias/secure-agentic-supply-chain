# Foundation (before M1) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restructure the repo into a uv workspace following Clean Architecture conventions, with automated quality gates (ruff, mypy, import-linter, pre-commit, gitleaks, CI) and the existing code migrated without behaviour drift.

**Architecture:**
- The workspace root holds tooling only.
- `packages/domain` holds identifier value objects with strict parsing.
- `tools/datagen` holds the synthetic-data generator, split by responsibility, with output byte-identical to today's.
- Root `tests/` keeps repo-level tests.

**Tech Stack:** uv 0.11 workspaces, hatchling (namespace package `supplychain`), Python ≥ 3.12, pytest, ruff, mypy, import-linter, pre-commit, gitleaks, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-11-29-engineering-architecture-design.md` (§5, §6, §8, §9, §10, §11.1)

## Global Constraints
- Import namespace is `supplychain` (PEP 420: **no** `supplychain/__init__.py`). Distributions are named `supplychain-domain` and `supplychain-datagen`.
- `packages/security` is **not** created in this plan (spec §11.1).
- Domain imports only the stdlib. `datagen` imports only `supplychain.domain` (plus Faker).
- Error messages never contain the rejected value.
- `mypy --strict` applies to `packages/*` and `tools/*`; root `tests/` run with the default mypy mode.
- ruff rules are `E,F,W,I,B,UP,SIM,N,S,PL,RUF,PT`, with line length 110. `S101,S105,S106` are ignored in tests.
- The committed files in `data/generated/` must stay **byte-identical**.
- Work only on `develop`; never push or merge to `main`; no AI attribution in commits.
- Every task ends with `make check` green. The last task adds the journal entry.

## Review Focus
1. **Faker's canonical CPF/CNPJ must still be accepted by the strict VOs.** Otherwise the generator's retry loop consumes the RNG differently and the data drifts. *Test:* Task 2 `test_committed_data_matches_generator` (byte check).
2. **A phone number or text around a CPF is rejected.** `"(52) 99822-4725"` and `"CPF 529.982.247-25"` must not parse. *Test:* Task 1 `test_cpf_rejects_non_canonical`.
3. **Errors never leak the value.** *Test:* Task 1 `test_errors_do_not_echo_value`.
4. **Fresh clone without Chrome:** render tests skip locally with a reason, but fail in CI (`CI=true`). *Test:* Task 3 `test_render_requires_browser_in_ci`.
5. **The architecture rules actually bite:** a forbidden import must fail `lint-imports`. *Test:* Task 4 step (temporary violating import → expect a non-zero exit).

---

### Task 1: Workspace + identifier value objects

**Files:**
- Create:
  - `packages/domain/pyproject.toml` (hatchling, `[tool.hatch.build.targets.wheel] packages = ["src/supplychain"]`)
  - `packages/domain/src/supplychain/domain/__init__.py`
  - `.../domain/errors.py`
  - `.../domain/identifiers.py`
  - `packages/domain/tests/test_identifiers.py`
- Modify: the root `pyproject.toml`:
  - `[tool.uv.workspace] members = ["packages/*", "tools/*"]`;
  - root `dependencies = ["supplychain-domain", "supplychain-datagen"]` with `[tool.uv.sources]` workspace = true;
  - dev group: pytest, ruff, mypy, import-linter, pre-commit.
- Delete: `src/` and `tests/test_br_ids.py`. Its cases move to the new test file.

**Interfaces (produces):**
- `class DomainError(Exception)` and `class InvalidIdentifier(DomainError)`. The message is `f"invalid {kind}"`, and never the value.
- `@dataclass(frozen=True, slots=True)` VOs `Cpf`, `Cnpj`, `Cnh`, `Plate`, each with:
  - `value: str` (normalised);
  - `@classmethod parse(cls, s: str) -> Self` (strips outer whitespace only, raises `InvalidIdentifier`);
  - `@classmethod is_valid(cls, s: str) -> bool`;
  - `__str__` returns the canonical display: `Cpf.formatted`/`Cnpj.formatted` are properties (`000.000.000-00` / `XX.XXX.XXX/XXXX-00`), `Plate` returns its value.
- The accepted formats are exactly spec §11.1's table. The check-digit algorithms come from the current `br_ids.py` (CPF, alphanumeric CNPJ with `ASCII−48`, CNH reference algorithm).
- `__post_init__` re-validates, so `Cpf("123")` (direct construction) also raises.

- [ ] **Step 1:** Write the failing tests:
  - Port every case from `tests/test_br_ids.py`, written as `Cpf.is_valid(...)`, `Cnpj.is_valid(...)` and so on.
  - Add `test_cpf_rejects_non_canonical`: `"(52) 99822-4725"`, `"CPF 529.982.247-25"`, `"529 982 247 25"` and `"529.982.24725"` all return False.
  - Add `test_cnh_rejects_punctuation`: `"909.990.397-29"` returns False.
  - Add `test_cnpj_lowercase_normalised`: `Cnpj.parse("12.abc.345/01de-35").value == "12ABC34501DE35"`.
  - Add `test_plate_normalised`: `Plate.parse("abc-1234").value == "ABC1234"`.
  - Add `test_outer_whitespace_ok`: `Cpf.parse(" 529.982.247-25\n").value == "52998224725"`.
  - Add `test_errors_do_not_echo_value`: `pytest.raises(InvalidIdentifier)` on `Cpf.parse("529.982.247-24")`, and `"529" not in str(exc)`.
  - Add `test_direct_construction_validates`: `Cpf("123")` raises.
  - Add `test_formatted`: `Cpf.parse("52998224725").formatted == "529.982.247-25"`.
- [ ] **Step 2:** Run `uv sync && uv run pytest packages/domain -q`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement `errors.py` and `identifiers.py`.
- [ ] **Step 4:** Run the same command. Expected: all PASS.
- [ ] **Step 5:** Commit `refactor(domain): identifier value objects with strict parsing (uv workspace)`.

### Task 2: `tools/datagen` — generator moved, split, byte-identical

**Files:**
- Create:
  - `tools/datagen/pyproject.toml` (deps: `supplychain-domain`, `faker==<the version pinned in uv.lock>`)
  - `tools/datagen/src/supplychain/datagen/{__init__.py,__main__.py,identifiers.py,tables.py,writer.py}`
  - `tools/datagen/tests/test_tables.py`
- Move `tests/test_synthetic_data.py` → `tools/datagen/tests/test_tables.py`, adapted.
- Delete: `data/__init__.py`, `data/generate.py`.
- Makefile `data:` becomes `uv run python -m supplychain.datagen data/generated`.

**Interfaces:**
- Consumes: `Cpf.is_valid`, `Cnpj.is_valid`, `Cnh.is_valid`, `Plate.is_valid`, and `Cpf.parse(...).formatted`.
- Produces:
  - `identifiers.make_cnh(rng: random.Random) -> str` and `identifiers.make_plate(rng, mercosul: bool = True) -> str`, the same algorithms as today;
  - `tables.SEED = 20261129`, `tables.COUNTS`, `tables.generate(seed: int = SEED) -> dict[str, list[dict[str, object]]]`;
  - in `tables.py`, private builders `_suppliers`, `_drivers`, `_customers`, `_inventory`, `_orders`, `_inspections`, each ≤ ~30 lines;
  - `writer.write(tables, out_dir: Path) -> list[Path]`;
  - `__main__.main(argv: list[str]) -> int`.

**Critical:** keep the **exact order of every Faker and `rng` call** from the current `data/generate.py`. The builders must be called in the same sequence and draw values in the same order. Builders receive the shared `fake`, `rng` and uniqueness sets as arguments; avoid module state.

- [ ] **Step 1:** Move and adapt the tests: same assertions, importing `supplychain.datagen.tables`/`writer` and VOs instead of `br_ids`. The `ROOT` for the committed-data path is the repo root (`Path(__file__).parents[3]`).
- [ ] **Step 2:** Run `uv run pytest tools/datagen -q`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement by moving the code.
- [ ] **Step 4:** Run `uv run pytest tools/datagen -q && make data && git diff --exit-code data/generated`. Expected: PASS and **no diff**.
- [ ] **Step 5:** Commit `refactor(datagen): generator moved to tools/datagen, split by table, output unchanged`.

### Task 3: Root tests and browser handling

**Files:**
- Modify: the root `pyproject.toml` `[tool.pytest.ini_options]`:
  - `testpaths = ["packages", "tools", "tests"]`;
  - `addopts = "--import-mode=importlib -q"`;
  - `pythonpath = ["tests"]`.
- Modify: `tests/test_render.py`, `tests/test_kb_corpus.py` (import the VOs instead of `br_ids`).
- Modify: the Makefile `test:` target to `uv run pytest`.

**Interfaces:** a module-level helper in `tests/test_render.py` named `browser_or_skip() -> None`. If no browser is found (the same lookup as the script: `$CHROME`, google-chrome, google-chrome-stable, chromium, chromium-browser), it calls `pytest.fail` when `os.environ.get("CI") == "true"` and `pytest.skip("Chrome/Chromium not installed")` otherwise.

- [ ] **Step 1:** Write `test_render_requires_browser_in_ci`. It monkeypatches `shutil.which` to return None, sets `CI=true`, and asserts that `browser_or_skip()` raises `pytest.fail.Exception`. With `CI` unset, it asserts `pytest.skip.Exception`.
- [ ] **Step 2:** Run `uv run pytest tests -q`. Expected: FAIL (helper missing).
- [ ] **Step 3:** Implement the helper, call it at the top of `test_renders_every_diagram_only_into_out_dir`, and update the imports in the KB test.
- [ ] **Step 4:** Run `make test`. Expected: every package's tests and the root tests are collected (≥ 59 tests) and PASS.
- [ ] **Step 5:** Commit `test: workspace-wide test collection; render tests skip locally without a browser, fail in CI`.

### Task 4: Quality gates (ruff, mypy, import-linter, pre-commit, gitleaks)

**Files:**
- Modify: the root `pyproject.toml`:
  - `[tool.ruff]` (rules in Global Constraints, `per-file-ignores` for `**/tests/**`);
  - `[tool.mypy]` `strict = true`, `files = ["packages", "tools"]`, `namespace_packages = true`, `explicit_package_bases = true`, `mypy_path` listing each member's `src`;
  - `[tool.importlinter]` with `root_packages = ["supplychain"]` and `include_external_packages = true`.
- Create: `.pre-commit-config.yaml` (ruff, ruff-format, gitleaks, check-added-large-files ≤ 2000 kB) and `.gitleaks.toml` (extend the default; allowlist the paths `data/kb/`, `data/generated/`, `**/tests/**`).
- Modify: Makefile with
  - `lint` (`ruff check . && ruff format --check . && lint-imports`);
  - `fmt` (`ruff check --fix . && ruff format .`);
  - `typecheck` (`mypy`);
  - `check: lint typecheck test`.

**Import-linter contracts** (only for modules that exist now; add the others when their packages appear):
1. `forbidden`: `supplychain.domain` must not import `faker, fastapi, strands, boto3, presidio_analyzer, redis, valkey, httpx, pydantic, supplychain.datagen`.
2. `forbidden`: `supplychain.datagen` must not import `supplychain.security` and `supplychain.orchestrator` (if import-linter rejects missing modules, defer this contract with a comment saying when to add it).

- [ ] **Step 1:** Add the configs and run `make lint`, `make typecheck`. Expected: real findings in the existing code.
- [ ] **Step 2:** Fix the findings: types, line length, naming. Don't silence them with `# noqa` unless the rule is wrong for that line; note any such exception in the ledger.
- [ ] **Step 3:** Prove the rules bite. Add a temporary `import faker` to `identifiers.py` and run `uv run lint-imports`. Expected: non-zero exit and the contract named. Then revert.
- [ ] **Step 4:** Run `uv run pre-commit install && uv run pre-commit run --all-files`. Expected: pass. gitleaks must not flag `onboarding-ti.md` or the JSONL.
- [ ] **Step 5:** Run `make check`. Expected: green.
- [ ] **Step 6:** Commit `chore: quality gates (ruff, mypy strict, import-linter, pre-commit, gitleaks)`.

### Task 5: CI, ADRs, README, journal

**Files:**
- Create:
  - `.github/workflows/ci.yml`: on push and PR to `develop`. `ubuntu-latest`, `astral-sh/setup-uv`, then `uv sync --frozen`, `make lint`, `make typecheck`, `make test` with `CI=true`.
  - `docs/adr/0002-clean-architecture-workspace.md`
  - `docs/adr/0003-quality-gates-definition-of-done.md`
  - `docs/journal/m0/06-engineering-foundation.md` (following the template)
- Modify:
  - README: add a CI badge `https://github.com/Oseiasdfarias/secure-agentic-supply-chain/actions/workflows/ci.yml/badge.svg?branch=develop` in the status-badge row; "Getting started" lists `make check`; "Tech stack" adds the quality tooling;
  - `docs/journal/README.md` index row.

- [ ] **Step 1:** Write the files.
- [ ] **Step 2:** Run `make check`. Expected: green.
- [ ] **Step 3:** Commit `ci: GitHub Actions workflow; ADRs 0002-0003; journal entry`, then `git push origin develop`.
- [ ] **Step 4:** Run `gh run watch --exit-status $(gh run list --branch develop --limit 1 --json databaseId --jq '.[0].databaseId')`. Expected: success. If it fails, fix, push, and re-check.
