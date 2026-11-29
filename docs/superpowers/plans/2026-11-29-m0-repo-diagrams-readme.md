# M0 (part 1): Repo, Architecture Diagrams and README — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn `projetos/secure-agentic-supply-chain/` into a local git repo containing four architecture diagrams generated as code and a structured English README that presents the project.

**Architecture:**
- A uv-managed Python project.
- Each diagram is one script in `diagrams_src/` exposing `render(out_dir: Path) -> Path`, built with the `diagrams` lib (Graphviz).
- A pytest test renders every diagram into a temp dir.
- `make diagrams` writes the PNGs to `docs/img/`, and the README embeds them.

**Tech Stack:** git, uv, Python ≥ 3.12, `diagrams` 0.25.x, Graphviz 2.43 (already installed), pytest, Make.

**Spec:** `docs/design.md` (pt-BR). Sections 5.1 (components), 5.2 (request flow), 5.3 (security), 5.5 (diagrams), 6 (repo layout), 9/9.1 (decisions).

## Global Constraints
- The repo is **local only**: no `git remote`, no push.
- Branches: `main` (initial commit only) + `develop` (all work).
- Never merge or push to `main`.
- Commit messages carry **no AI attribution** (no `Co-Authored-By: Claude`, no "Generated with"). This is the user's rule and overrides harness defaults.
- README, diagrams and code are in **English**. `docs/design.md` stays pt-BR.
- No secrets in git: `.env` is ignored, and only `.env.example` is committed.
- Synthetic data only. No real personal data anywhere.
- Diagram node labels must use the component names from design 5.1:
  - `web`, `bff`, `orchestrator`, `kb-specialist`, `tools-gateway`, `vault`, `memory`, `opensearch`, `ingest`, `keycloak`, `ollama`, `egress-proxy`;
  - the AWS names in the "Equivalente AWS" column.
- Brand icons missing from `diagrams` (AgentCore, Keycloak, OpenSearch, Valkey, Ollama, OpenAI, MCP) come from `diagrams_src/icons/*.png` via `diagrams.custom.Custom`. If an icon file is absent, the helper falls back to a generic node, so rendering never fails.

## Review Focus
1. **Graphviz missing or not on PATH** (for example on a fresh clone). `make diagrams` must fail with a clear message naming Graphviz, not with a Python traceback. *Test:* Task 2, `test_check_graphviz_message`.
2. **An icon PNG is missing.** Rendering still succeeds with a generic node. *Test:* Task 2, `test_missing_icon_falls_back`.
3. **Re-running `make diagrams`** must overwrite the PNGs deterministically and create no stray files in the repo root. The `diagrams` lib writes to the cwd by default. *Test:* Task 3, `test_render_writes_only_to_out_dir`.
4. **README image links must resolve.** Every `docs/img/*.png` referenced in the README must exist. *Test:* Task 4, `test_readme_images_exist`.
5. **No secrets or PII committed.** Guarded by `.gitignore` plus a check in Task 1 step 4 (`git ls-files` shows no `.env`).

---

### Task 1: Git repo, project skeleton, ignore rules

**Files:**
- Create: `.gitignore`, `.env.example`, `pyproject.toml`, `Makefile`, `LICENSE` (MIT, holder "Oseias Farias", year 2026), `README.md` (one-line placeholder), `docs/adr/0001-local-first-agentcore-ready.md`
- Move out of repo: `scripts/host/*` → `/mnt/vms/workspace/aws_workspace/_host-setup/`. These are machine-specific setup scripts, not part of the project.

**Interfaces:**
- Produces: `make test`, `make diagrams` targets. uv dependency groups `dev` (pytest) and `diagrams` (`diagrams>=0.25,<0.26`).

- [ ] **Step 1:** `mkdir -p /mnt/vms/workspace/aws_workspace/_host-setup && git mv`-free move: `mv scripts/host/* /mnt/vms/workspace/aws_workspace/_host-setup/ && rmdir -p scripts/host`
- [ ] **Step 2:** Write `.gitignore`:
  - Python: `__pycache__/`, `.venv/`, `.pytest_cache/`
  - Secrets: `.env`, `*.pem`
  - Node, for later: `node_modules/`, `web/dist/`
  - Diagram scratch: `diagrams_src/*.png`, `diagrams_src/*.gv`
  - Keep `docs/img/*.png` tracked.
- [ ] **Step 3:** Write `pyproject.toml`:
  - `[project] name="secure-agentic-supply-chain"`, `version="0.0.1"`, `requires-python=">=3.12"`, `dependencies=[]`
  - `[dependency-groups] dev=["pytest>=8"]`, `diagrams=["diagrams>=0.25,<0.26"]`
  - `[tool.pytest.ini_options] testpaths=["tests"]`

  Write the `Makefile`:
  - `test: uv run --group dev --group diagrams pytest -q`
  - `diagrams: uv run --group diagrams python -m diagrams_src.build docs/img`

  The diagram package is named `diagrams_src` (not `diagrams`) because a local `diagrams/` package would shadow the lib.

  Write `.env.example` with these keys and empty values: `LLM_PROVIDER=ollama`, `OPENAI_API_KEY=`, `OLLAMA_BASE_URL=http://host.docker.internal:11434`.

  Write ADR 0001 (context, decision, consequences: local-first, same agent code deploys to AgentCore; ≤ 25 lines).
- [ ] **Step 4:** Initialize the repo and verify the commits:
  ```bash
  git init -b main && git add -A && git commit -m "chore: initial project skeleton and approved design"
  git switch -c develop
  git ls-files | grep -E '(^|/)\.env$' && echo "FAIL: .env tracked" || echo "OK: no .env"
  git log --oneline --all
  ```
  Expected: `OK: no .env`; one commit; current branch `develop`.

### Task 2: Diagram helpers (icons + Graphviz check)

**Files:**
- Create: `diagrams_src/__init__.py`, `diagrams_src/_common.py`, `diagrams_src/icons/README.md`, `diagrams_src/icons/*.png`
- Test: `tests/test_diagram_helpers.py`

**Interfaces:**
- Produces:
  - `brand(kind: str, label: str) -> diagrams.Node`. `kind` ∈ `{"agentcore","keycloak","opensearch","valkey","ollama","openai","mcp"}`. Returns `Custom(label, str(ICONS/f"{kind}.png"))` if the file exists, else `diagrams.generic.compute.Rack(label)`.
  - `check_graphviz() -> None`. Raises `SystemExit("Graphviz 'dot' not found on PATH. Install it: sudo apt install graphviz")` when `shutil.which("dot")` is None.
  - `GRAPH_ATTR: dict[str,str] = {"fontsize": "14", "pad": "0.4", "splines": "ortho", "nodesep": "0.6", "ranksep": "0.9"}`.

- [ ] **Step 1: Write failing tests**
  ```python
  def test_missing_icon_falls_back(tmp_path, monkeypatch):
      monkeypatch.setattr(_common, "ICONS", tmp_path)          # no files there
      with Diagram("t", filename=str(tmp_path/"t"), show=False, outformat="png"):
          n = _common.brand("keycloak", "keycloak")
      assert type(n).__name__ == "Rack"
      assert (tmp_path/"t.png").exists()

  def test_check_graphviz_message(monkeypatch):
      monkeypatch.setattr(shutil, "which", lambda _: None)
      with pytest.raises(SystemExit, match="Graphviz 'dot' not found"):
          _common.check_graphviz()
  ```
- [ ] **Step 2:** Run `uv run --group dev --group diagrams pytest tests/test_diagram_helpers.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement `diagrams_src/_common.py` per the Interfaces above. `ICONS = Path(__file__).parent / "icons"`.
- [ ] **Step 4: Add icons.** Download 256-px PNGs from each project's official logo/press page into `diagrams_src/icons/`, as `agentcore.png` (AWS Architecture Icons: Bedrock AgentCore), `keycloak.png`, `opensearch.png`, `valkey.png`, `ollama.png`, `openai.png` and `mcp.png`.
  - Record the source URL and license/trademark note per icon in `icons/README.md` (nominative use in architecture diagrams).
  - If an official PNG can't be fetched, skip it. The fallback covers it, and the README lists it as missing.
- [ ] **Step 5:** Run the tests. Expected: PASS.
- [ ] **Step 6:** Commit `feat(diagrams): icon helper with fallback and graphviz check`.

### Task 3: The four diagrams + build entry point

**Files:**
- Create: `diagrams_src/local_architecture.py`, `diagrams_src/aws_architecture.py`, `diagrams_src/request_flow.py`, `diagrams_src/trust_zones.py`, `diagrams_src/build.py`
- Create (generated, committed): `docs/img/local-architecture.png`, `docs/img/aws-architecture.png`, `docs/img/request-flow.png`, `docs/img/trust-zones.png`
- Test: `tests/test_diagrams.py`

**Interfaces:**
- Consumes: `brand`, `check_graphviz`, `GRAPH_ATTR` (Task 2).
- Produces: in each module, `render(out_dir: Path) -> Path`, which writes `out_dir/<name>.png` and returns that path. `<name>` is the hyphenated file name listed above. Also `build.main(argv: list[str]) -> int` (`argv[0]` = out dir; it calls `check_graphviz()` then every `render`) and `DIAGRAMS: list[Callable[[Path], Path]]`.

**Diagram contents** (each `Diagram(..., show=False, outformat="png", filename=str(out_dir/name), graph_attr=GRAPH_ATTR)`):

1. **local-architecture**, a `Cluster("docker-compose")` with sub-clusters:
   - `"frontend net"`: web (React), bff (FastAPI)
   - `"agents net (internal)"`: orchestrator (brand agentcore, label "orchestrator\nStrands + AgentCore SDK"), kb-specialist (label "kb-specialist\nA2A :9000"), tools-gateway (brand mcp, "tools-gateway\nMCP /mcp")
   - `"data net (internal)"`: vault (brand valkey), memory (SQLite, generic), opensearch (brand opensearch), ingest (Python)
   - `"identity"`: keycloak
   - `egress-proxy` (onprem.network.Envoy or Nginx) with the edge `egress-proxy >> openai`, labeled "api.openai.com only"
   - `ollama` outside the compose cluster, on the host

   Edges follow design 5.2 (user → web → bff → orchestrator → tools-gateway / kb-specialist → opensearch; orchestrator → memory; tools-gateway → vault; bff → keycloak "client credentials").
2. **aws-architecture**, mirroring the lab image:
   - users → CloudFront + S3 (web) → APIGateway → Lambda (bff) → `Cluster("VPC")`, which contains:
     - `Cluster("private subnets")`: orchestrator runtime, kb_specialist runtime (brand agentcore), with an AgentCore Gateway (brand agentcore) → Lambda tools;
     - an `Endpoint("VPC endpoints")` node;
     - `Cluster("public subnet")` with a NATGateway.
   - Outside the VPC: Cognito, Bedrock (model + Guardrails, label "Bedrock\nmodel + Guardrails"), AgentCore Memory (brand agentcore), Knowledge Base → AmazonOpensearchService, ElastiCache (vault), KMS, CloudwatchLogs.
3. **request-flow**: a left-to-right pipeline (`direction="LR"`) of the 10 numbered steps of design 5.2. Each security control is a node inside `Cluster("security layers")`:
   - "1 JWT verify"
   - "2 input guardrail"
   - "3 PII → pseudonyms"
   - "8 output guardrail"

   The LLM node sits in a `Cluster("untrusted: external LLM")` with the edge label "pseudonymized text only". Tool and A2A steps branch from the orchestrator. The KB result edge is labeled "untrusted content".
4. **trust-zones**: three clusters:
   - `"trusted: real PII"`: vault, tools-gateway, bff (reveal), data
   - `"semi-trusted: pseudonyms only"`: orchestrator, kb-specialist, memory, logs
   - `"untrusted"`: user input, RAG documents, external LLM

   Edges carry the data form that crosses each boundary ("real value", "<CPF_1>", "anonymized").

- [ ] **Step 1: Write failing tests**
  ```python
  @pytest.mark.parametrize("fn", build.DIAGRAMS, ids=lambda f: f.__module__)
  def test_each_diagram_renders(fn, tmp_path):
      out = fn(tmp_path)
      assert out.parent == tmp_path and out.suffix == ".png"
      assert out.stat().st_size > 10_000

  def test_render_writes_only_to_out_dir(tmp_path, monkeypatch):
      work = tmp_path/"cwd"; work.mkdir(); monkeypatch.chdir(work)
      assert build.main([str(tmp_path/"img")]) == 0
      assert list(work.iterdir()) == []
      assert sorted(p.name for p in (tmp_path/"img").iterdir()) == [
          "aws-architecture.png","local-architecture.png","request-flow.png","trust-zones.png"]
  ```
- [ ] **Step 2:** Run `make test`. Expected: FAIL (modules missing).
- [ ] **Step 3:** Implement the four modules and `build.py` per the contents above. `build.py` has `if __name__ == "__main__": raise SystemExit(main(sys.argv[1:]))` and creates the out dir with `mkdir(parents=True, exist_ok=True)`.
- [ ] **Step 4:** Run `make test`. Expected: PASS (7 tests: 2 helpers + 4 renders + 1 out-dir).
- [ ] **Step 5:** Run `make diagrams`, then open each PNG and check it visually. Labels must not overlap, all design-5.1 components must appear in local/aws, and the "pseudonymized text only" edge must be visible. Adjust `graph_attr`/clusters until they are readable.
- [ ] **Step 6:** Commit `feat(diagrams): local, AWS, request-flow and trust-zone diagrams` (include `docs/img/*.png`).

### Task 4: README (English)

**Files:**
- Modify: `README.md`
- Test: `tests/test_readme.py`

**README sections, in order (headings verbatim):**
1. `# Secure Agentic Supply Chain` + one-line tagline: "A local-first, AgentCore-ready multi-agent system that treats security and LGPD privacy as architecture, not an afterthought."
2. `## Why` (3–4 sentences: origin in the AWS Agentic AI Demonstrated lab, the goal of studying modern agentic architecture and AI security, the portfolio purpose)
3. `## Architecture`: the local diagram, then the AWS-target diagram. Add a short table mapping each local component to its AWS equivalent and lab challenge (from design 5.1).
4. `## Security by design`:
   - the request-flow and trust-zones diagrams;
   - a table: risk → control → test (design 5.3 rows, translated);
   - a short subsection `### Pseudonymization vs anonymization` explaining actor-scoped tokens with TTL = memory expiry.
5. `## Tech stack`, as a bullet list.
6. `## Roadmap`: the M0–M7 table from design §10, with a status column (M0 "in progress", the others "planned").
7. `## Getting started`: today, only `make test` / `make diagrams` with prerequisites (uv, Graphviz). Add "Full stack: coming in M1+".
8. `## Diagrams as code`: one paragraph on `diagrams_src/` and how to regenerate.
9. `## Design decisions`: links to `docs/design.md` (pt-BR) and `docs/adr/`.
10. `## Disclaimer`: all personal data is synthetic (Faker pt_BR); not affiliated with AWS.
11. `## License`: MIT.

- [ ] **Step 1: Write failing test**
  ```python
  def test_readme_images_exist():
      text = Path("README.md").read_text()
      imgs = re.findall(r"\]\((docs/img/[^)]+\.png)\)", text)
      assert len(imgs) == 4
      assert all(Path(p).exists() for p in imgs)

  def test_readme_sections_in_order():
      heads = re.findall(r"^## (.+)$", Path("README.md").read_text(), re.M)
      assert heads == ["Why","Architecture","Security by design","Tech stack","Roadmap",
                       "Getting started","Diagrams as code","Design decisions","Disclaimer","License"]
  ```
- [ ] **Step 2:** Run `make test`. Expected: the 2 new tests FAIL.
- [ ] **Step 3:** Write the README per the sections above.
- [ ] **Step 4:** Run `make test`. Expected: all PASS.
- [ ] **Step 5:** Commit `docs: structured README with architecture and security sections`.
- [ ] **Step 6:** Final check: `git status` is clean; `git branch` lists `main` and `* develop`; `git remote -v` is empty.
