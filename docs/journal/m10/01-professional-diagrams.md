# M10 · 01 — Diagrams that read like architecture (backlog P13)

- **Date:** 2026-12-16
- **Commits:** see `git log --grep "diagrams"`
- **Lab challenge:** —

## Context
The first item of the [backlog](../../backlog.md) after M9. The HTML/CSS diagrams of M8–M9 had no component-to-component edges, so they did not say who calls whom, and they looked like a product page rather than the diagrams of a professional project. The decision and its alternatives are in [ADR 0013](../../adr/0013-diagrams-c4-mermaid-drawio.md).

## What was built
- Seven Mermaid diagrams in [`site/diagrams/`](../../../site/diagrams/), each with a `.pt-BR.mmd` twin:
  - `context` (C4 level 1), replacing `glance`;
  - `containers` (C4 level 2), replacing `local-architecture`;
  - `agents` (the agents and their tools);
  - `request-flow` as a sequence diagram, with the participants boxed by trust zone;
  - `data-flow` with trust boundaries, replacing `trust-zones`;
  - `rag` and `memory`.
- The AWS target in draw.io, [`docs/diagrams/aws-architecture.drawio`](../../diagrams/aws-architecture.drawio): official AWS icons and groups, English and Portuguese pages, exported to light and dark SVGs.
- `scripts/sync_diagrams.py` (`make diagrams`), `scripts/check_diagrams.sh` (`make diagrams-check`), `make diagrams-aws`, and a `diagrams` CI job.
- The site's hook renders `{{diagram:name}}` from the `.mmd` file, or from the SVGs, with the image for the other theme hidden by Material.
- Removed: the 8 HTML diagrams, 16 PNGs, `scripts/render_diagrams.py`, its test and `diagrams.css`.

## How it works
1. The site: the hook replaces `{{diagram:name}}` with `<pre class="mermaid"><code>…</code></pre>`, the markup Material's Mermaid support picks up. Raw HTML is used because a fenced block inside the home page's `<div>` would not be parsed.
2. The README: each diagram sits between `<!-- diagram:name -->` and `<!-- /diagram -->`. `make diagrams` rewrites the block from the English source, and `test_readme_diagrams_match_their_sources` fails when the two drift.
3. The AWS diagram: the hook emits two `<img>`, `…svg#only-light` and `…-dark.svg#only-dark`, each linking to the full-size SVG. The README uses a `<picture>` with the same files.

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| C4 levels + one sequence + one data-flow diagram | One big architecture diagram | Each diagram answers one question, so none needs to be wide (the reason M8 dropped edges). |
| Mermaid for structure and flows | Structurizr, D2, HTML tiers | Rendered natively by GitHub and Material, in the reader's theme, as text in pull requests. |
| draw.io for AWS | Mermaid, Python `diagrams` | The official icons and groups are what make an AWS diagram read as one. |
| Portuguese SVGs named `-pt-BR.svg` | `.pt-BR.svg` | mkdocs-static-i18n treats `name.pt-BR.svg` as the translation of `name.svg` and moves it. |
| Edges from the code, not the old diagrams | Redraw the old content | The old request flow showed a `list_orders` tool that does not exist; the new one uses `customers___find_orders_by_cpf`. Memory is SQLite inside the orchestrator, not a container, and the BFF uses two Valkey users (reveal, erase). |

## Problems and fixes
- **Crossings in the containers diagram.** Mermaid places nodes in declaration order: declaring the business data before the vault, and straight edges (`curve: linear`), removed the crossings near the vault.
- **Agents and memory came out badly** left-to-right (a crossing, then a long detour). Agents became top-down; memory keeps its two stores between the write and the read path.
- **draw.io's shape catalogue is partial in the menus.** A probe page rendered candidate names: `bedrock_agentcore`, `elasticache_for_valkey` and `endpoints` exist; OpenSearch's icon is `elasticsearch_service`.
- **Edges crossed icon labels** in the AWS diagram. Icons now sit on a grid with gutters, and edges leave from the sides through waypoints.
- **Both theme images showed** on the site: a `display: block` rule on the image beat Material's `display: none` for the other theme. The rule now only sets the width.
- **Each SVG weighed 700 KB** with embedded fonts. Exported with `--embed-svg-fonts false`: 117 KB.
- **The Docker image of draw.io was not used:** Docker's disk had 14 GB free, below the 20 GB floor. The desktop AppImage, run with `xvfb-run`, needs no Docker.

## Verification
- `tests/test_diagrams.py` (19 tests): twins with the same nodes, zones, arrows and classes; the request flow verifies the token, guards the input and stores the CPF in the vault before the first message to the model, which carries `<CPF_1>`; the LLM only talks to the orchestrator; nothing goes straight from the trusted to the untrusted zone; only the egress proxy leaves the private network; the specialist has one read-only tool; the AWS file uses official shapes and the expected nesting on both pages; each SVG carries the labels of its language.
- Mutation check: an edge `orch --> ollama` fails two tests; a prompt with the real CPF fails the request-flow test.
- `make diagrams-check`: all 14 Mermaid files parse with Mermaid CLI 11.
- `make check`: 625 tests pass; `mkdocs build --strict` passes; the architecture, AWS and request-flow pages were checked in a browser.

## Files
- `site/diagrams/*.mmd`: the seven diagrams and their translations.
- `docs/diagrams/aws-architecture.drawio`, `docs/img/aws-architecture*.svg`: the AWS target and its exports.
- `site/hooks/diagrams.py`, `site/hooks/assets.py`: Mermaid and SVG rendering; the image copy is rebuilt on each build.
- `scripts/sync_diagrams.py`, `scripts/check_diagrams.sh`, `Makefile`, `.github/workflows/ci.yml`.
- `tests/test_diagrams.py`, `tests/test_readme.py`.
- `README.md`, `site/docs/architecture*.md`: the new diagrams, a C4 context section and a legend.

## For the docs site
A before/after of the containers diagram (tiers vs real edges) makes the point of the change in one image.

## Next
P01 (evals) in the backlog.
