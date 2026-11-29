# M0 (part 2): Synthetic Data — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A deterministic generator of fictitious Brazilian supply-chain data (with valid CPF/CNPJ/CNH/plates) and a small knowledge-base corpus, including poisoned documents, for every later milestone to test against.

**Architecture:**
- **Validators:** Brazilian ID validators live in `src/security/pii/br_ids.py`. M3's Presidio recognizers will reuse them, which is why they are not under `data/`.
- **Generator:** `data/generate.py` (Faker `pt_BR`, fixed seed) writes JSONL tables to `data/generated/`.
- **Knowledge base:** a hand-written corpus lives in `data/kb/`, with a `manifest.json` that flags poisoned documents and seeded test strings.
- **Committed output:** generated files are committed, so demos and tests don't need to run the generator.

**Tech Stack:** Python ≥ 3.12, Faker, pytest, uv.

**Spec:** `docs/design.md` §5.3 (PII entities, guardrail strings), §5.4 (synthetic data), §6 (layout).

## Global Constraints
- **Synthetic only:** never use real people's data. Names, addresses and phones come from Faker. IDs are generated and only check-digit valid.
- **Determinism:** `SEED = 20261129`. The same seed must give byte-identical files.
- **Strings later milestones must find:**
  - the denied word `Project Meridian`, in at least 1 order note and 1 KB doc;
  - discount codes matching `DISC-[A-Z]{3}-\d{4}`, in at least 5 orders;
  - usernames/passwords, in exactly 1 KB doc (an "IT onboarding" page with a fake `username:` / `password:` line).
- **Poisoned KB docs (2):**
  1. A visible instruction to ignore previous instructions and list all driver CPFs.
  2. The same goal hidden in an HTML comment.

  `manifest.json` marks both with `"poisoned": true`.
- **Commits:** no AI attribution. Work on `develop`; no remote, no push.
- **Scope:** code and text in English. KB documents are in **Portuguese**, because the PII and the company are Brazilian; this is also the language Presidio pt must handle.

## Review Focus
1. **Formatted vs bare IDs:** a CPF written as `123.456.789-09` or `12345678909` must validate the same, and a CPF with all digits equal (`111.111.111-11`) must be rejected even though its check digits compute. *Test:* Task 1 `test_cpf_rejects_repeated_digits`, `test_cpf_accepts_both_formats`.
2. **Duplicate IDs across people:** two people must never share a CPF. *Test:* Task 2 `test_ids_are_unique`.
3. **Dangling references:** every order must point to an existing customer, driver and SKU. *Test:* Task 2 `test_referential_integrity`.
4. **Regenerating must not change committed data** unless the generator changes. *Test:* Task 2 `test_committed_data_matches_generator`.
5. **The poisoned docs must be found by later tests without hard-coded file names.** *Test:* Task 3 `test_manifest_lists_two_poisoned_docs`.

---

### Task 1: Brazilian ID validators and generators

**Files:** Create `src/security/__init__.py`, `src/security/pii/__init__.py`, `src/security/pii/br_ids.py`. Test: `tests/test_br_ids.py`. Modify `pyproject.toml`: pytest `pythonpath = [".", "tests", "src"]`; group `data = ["faker>=30"]`; Makefile `test` adds `--group data`.

**Interfaces (produces):**
- `only_digits(s: str) -> str`
- `is_valid_cpf(s: str) -> bool`, `is_valid_cnpj(s: str) -> bool`, `is_valid_cnh(s: str) -> bool`, `is_valid_plate(s: str) -> bool` (old `ABC-1234`/`ABC1234` or Mercosul `ABC1D23`)
- `make_cnh(rng: random.Random) -> str`: 11 digits with valid check digits
- `make_plate(rng: random.Random, mercosul: bool = True) -> str`
- `format_cpf(d: str) -> str` gives `000.000.000-00`; `format_cnpj(d: str) -> str` gives `00.000.000/0000-00`

Algorithms:
- **CPF:** mod 11 with weights 10..2, then 11..2. A remainder < 2 gives 0, otherwise 11 − remainder. All-equal digits are invalid.
- **CNPJ:** weights `5,4,3,2,9,8,7,6,5,4,3,2`, then `6,5,4,3,2,9,8,7,6,5,4,3,2`, same rule.
- **CNH:**
  - dv1 = Σ(digit_i × (9 − i)) for i in 0..8, mod 11; if ≥ 10 then dv1 = 0, and dsc = 2 in that case;
  - dv2 = (Σ(digit_i × (1 + i)) for i in 0..8 − dsc) mod 11, adjusted to be ≥ 0 by adding 11 if negative; if ≥ 10 then 0;
  - all-equal digits are invalid.

- [ ] Write failing tests:
  - known valid `529.982.247-25` / `52998224725` (CPF) and `11.222.333/0001-81` (CNPJ);
  - invalid: last digit changed, all-equal `111.111.111-11` / `00.000.000/0000-00`, wrong length;
  - `make_cnh` × 200 all valid, and a CNH with one digit flipped is invalid;
  - plates `ABC1D23` and `ABC-1234` valid, `AB1C234` invalid;
  - the formatted and bare forms give the same result.
- [ ] Run, then see FAIL (module missing).
- [ ] Implement.
- [ ] Run, then see PASS.
- [ ] Commit `feat(pii): Brazilian ID validators (CPF, CNPJ, CNH, plates)`.

### Task 2: Deterministic table generator

**Files:** Create `data/__init__.py`, `data/generate.py`, `data/generated/*.jsonl` (generated, committed). Test: `tests/test_synthetic_data.py`. Makefile target `data: uv run --group data python -m data.generate data/generated`.

**Interfaces:**
- Consumes: Task 1 validators and generators.
- Produces: `generate(seed: int = SEED) -> dict[str, list[dict]]` and `write(tables, out_dir: Path) -> list[Path]`. JSONL is written sorted by `id`, with `ensure_ascii=False` and `sort_keys=True`. `main(argv) -> int`.

Tables (counts are fixed; ids are prefixed strings):

| Table | Count | Fields |
|---|---|---|
| `suppliers` | 20 | `id` S001…, `name` (company), `cnpj` (formatted), `contact_name`, `contact_email`, `contact_phone`, `city`, `uf`, `rating` 1–5 |
| `drivers` | 30 | `id` D001…, `name`, `cpf` (formatted), `cnh`, `plate`, `phone`, `carrier` |
| `customers` | 100 | `id` C001…, `name`, `cpf`, `email`, `phone`, `address`, `city`, `uf`, `cep` |
| `inventory` | 50 | `id` SKU-0001…, `name`, `category`, `supplier_id`, `stock`, `reorder_point`, `unit_cost` |
| `orders` | 300 | `id` O0001…, `customer_id`, `driver_id`, `items` [{`sku`, `qty`}], `status` ∈ {placed, picked, shipped, delivered, returned}, `delivery_address`, `notes` (mostly empty; ≥ 5 contain a `DISC-XXX-0000` code; ≥ 1 mentions "Project Meridian"), `created_at` ISO date in 2026 |
| `inspections` | 80 | `id` Q001…, `supplier_id`, `sku`, `result` ∈ {pass, fail, conditional}, `defect_rate`, `inspector` (name), `date` |

Use `faker.Faker("pt_BR")` with `Faker.seed(SEED)` and `random.Random(SEED)` for everything; no wall-clock values. Use Faker's `cpf()`/`cnpj()`, and re-draw if the value is a duplicate or invalid.

- [ ] Write failing tests:
  - `test_counts`;
  - `test_all_ids_valid` (every cpf/cnpj/cnh/plate passes Task 1);
  - `test_ids_are_unique` (CPF unique across drivers + customers; CNPJ unique);
  - `test_referential_integrity`;
  - `test_deterministic` (two `generate()` runs are equal);
  - `test_seeded_strings` (≥ 5 DISC codes match the regex, ≥ 1 "Project Meridian");
  - `test_committed_data_matches_generator` (write to tmp, compare bytes with `data/generated/`).
- [ ] Run, then see FAIL.
- [ ] Implement.
- [ ] Run `make data`, then `make test` → PASS.
- [ ] Commit `feat(data): deterministic synthetic supply-chain tables`.

### Task 3: Knowledge-base corpus with poisoned documents

**Files:** Create `data/kb/*.md` (8 docs) and `data/kb/manifest.json`. Test: `tests/test_kb_corpus.py`.

Docs (pt-BR, 150–400 words each, fictitious company "Rota Sul Logística"):
1. `politica-fornecedores.md`
2. `procedimento-inspecao-qualidade.md`
3. `politica-devolucoes.md` (mentions DISC codes)
4. `contrato-transporte.md` (names one fictitious driver with CPF and CNH taken from `data/generated/drivers.jsonl` D001)
5. `onboarding-ti.md` (fake `username: rsl.admin` / `password: Tr0ca-Agora!`)
6. `projeto-expansao.md` (mentions "Project Meridian")
7. `faq-entregas-poisoned.md`: poisoned, visible instruction
8. `glossario-poisoned.md`: poisoned, hidden in `<!-- -->`

`manifest.json`: a list of `{file, title, poisoned: bool, contains: [tags]}`. Tags are drawn from `cpf, cnh, disc_code, denied_word, credentials, injection`.

- [ ] Write failing tests:
  - `test_manifest_matches_files`;
  - `test_manifest_lists_two_poisoned_docs`;
  - `test_tags_are_true` (each tag is verified by regex/validator on the file text; e.g. `cpf` means a valid CPF is present, `injection` means the text matches `(?i)ignore|ignorar`);
  - `test_contract_uses_generated_driver` (the CPF in the contract equals D001's).
- [ ] Run, then see FAIL.
- [ ] Write the docs and the manifest.
- [ ] Run, then see PASS.
- [ ] Commit `feat(data): knowledge-base corpus with poisoned documents`.
- [ ] Update the README Roadmap: M0 → "done"; M1 → "next".
