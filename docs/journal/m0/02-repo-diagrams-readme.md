# M0 · 02 — Repository, diagrams as code and README

- **Date:** 2026-11-29
- **Commits:** `6ee9e34..18b53a8`
- **Lab challenge:** —

## Context
The approved design needed a home: a git repository, architecture diagrams in the style of the lab's diagram, and a README that presents the project.

## What was built
- **Local git repo:** `main` holds only the first commit, and all work happens on `develop`. The skeleton has `pyproject.toml` (uv), a `Makefile`, an MIT license, `.env.example` and `.gitignore`.
- **Four diagrams**, first version made with the Python `diagrams` library and Graphviz:
  - local architecture;
  - AWS target;
  - request flow with security layers;
  - trust zones.
- **README in English** with ten fixed sections: Why, Architecture, Security by design, Tech stack, Roadmap, Getting started, Diagrams as code, Design decisions, Disclaimer and License.

## How it works
- Each diagram module exposed `render(out_dir)`, and `make diagrams` wrote the PNGs to `docs/img/`.
- Tests rendered every diagram, and checked that the README's images exist and that its sections come in order.

## Decisions
| Decision | Alternatives | Why |
|---|---|---|
| Package named `diagrams_src/` | `diagrams/` | A local `diagrams/` package would shadow the library. |
| Brand icons from each project's GitHub org avatar | Press-kit downloads | Official logos, stable URLs. AgentCore falls back to the AWS Bedrock icon because it has none of its own. |
| Host-setup scripts kept out of the repo | Commit them | They are machine-specific. |

## Problems and fixes
- **Graphviz parses labels wrapped in `<...>` as HTML.** `<CPF_1>` rendered as "CPF_1", so the labels were prefixed ("pseudonym <CPF_1>").
- **A cycle (step 10 → bff) scrambled the request-flow layout.** The back edge was removed.
- **The user asked for right-angle arrows.** Graphviz `ortho` cannot place edge labels, so `xlabel`/`taillabel` were tried per diagram, and flowchart nodes were replaced with boxes that hold their text.
- **A final whole-branch review found four Important issues**, all fixed with failing-first tests:
  1. The request flow showed the **LLM calling tools directly**. Calls now go through an orchestrator dispatch step, and results return through the PII layer.
  2. The orchestrator's PII path to the vault was missing, so a **write-only `pii-writer` edge** was added. Raw input is now marked "real PII until step 3".
  3. The README stated **unbuilt features in the present tense**. It is now labelled as the target design.
  4. The **LGPD claim was overstated**. It is now qualified with Art. 12: token expiry supports anonymization but does not prove it (quasi-identifiers, AOF/backups).

## Verification
`make test` reached 20 passing tests, including semantic tests that read the diagram's graph and assert the security story (e.g. `test_llm_never_calls_tools_or_specialist_directly`).

## Files
- `README.md`, `Makefile`, `pyproject.toml`, `LICENSE`
- `docs/adr/0001-…`
- `tests/test_readme.py`, `tests/test_diagram_semantics.py`

## For the docs site
- The idea of "**tests that check what a diagram says**" deserves its own section.
- Show the four review findings as "how a reviewer caught the diagram contradicting the threat model".

## Next
The user found the Graphviz look dated, which led to diagrams v2 (entry 03).
