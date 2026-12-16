# ADR 0013 — Diagrams: C4 in Mermaid, the AWS target in draw.io

- **Status:** accepted · 2026-12-16 · supersedes the diagram choices of M0 (journal M0 · 02–03) and M9 (journal M9 · 03)

## Context
This is the third diagram pipeline. Graphviz (M0) had real edges but looked dated. ELK.js in HTML (M0) kept orthogonal edges and looked modern. In M8 the site moved to HTML/CSS "tiers" of icon cards, because wide diagrams shrank until they were unreadable in the site's column, and M9 rendered those into PNGs for the README with headless Chrome.

The tiers solved the width problem by dropping component-to-component edges: one connector joined a whole layer to the next. The result read like a product page, not an architecture diagram:
- no one could tell who calls whom (the "Bearer JWT" connector seemed to leave Keycloak, which never calls an agent);
- the request flow was a grid of ten cards read in zig-zag;
- the AWS diagram ignored the AWS conventions (official groups, icon with the name below) and named a DynamoDB table it did not draw;
- trust zones were a separate drawing, colour carried meaning without a legend, and three icon styles were mixed;
- keeping it meant HTML, CSS, a build hook, headless Chrome, light and dark PNGs and a Portuguese twin of each.

## Decision
- **Notation: the C4 model** for structure (context, containers, the agents as components), a **sequence diagram** for one request, and a **data-flow diagram** with trust boundaries drawn as dashed frames that the arrows cross. Every arrow is a real call, labelled with protocol and credential.
- **Mermaid** for those seven diagrams: `site/diagrams/<name>.mmd` and `<name>.pt-BR.mmd`. GitHub and Material render Mermaid natively, as SVG, in the reader's theme, so the PNGs, the Chrome step and the light/dark pairs go away. The README carries copies between `<!-- diagram:… -->` markers, written by `scripts/sync_diagrams.py`; a test fails when they drift.
- **draw.io** for the AWS target: `docs/diagrams/aws-architecture.drawio`, page 1 English, page 2 Portuguese, with the official AWS Architecture Icons and groups (AWS Cloud › Region › VPC › private subnet). `make diagrams-aws` exports four SVGs (two languages × two themes). A Mermaid flowchart cannot show the official icons on GitHub, and an AWS diagram without them does not look like one.
- **One visual language:** transparent nodes with neutral outlines; red only for security controls and trust boundaries; dashed for external or optional; cylinders for data stores; dotted arrows for optional or asynchronous calls; a legend where the colours carry meaning.
- **Width is handled by splitting, not by dropping edges:** each diagram answers one question (C4 levels, one flow), so none needs to be wide.

## Alternatives considered
| Option | Why not |
|---|---|
| Keep the HTML tiers, add edges | Edges between cards need a layout engine again (ELK), which is what M8 moved away from. |
| Structurizr DSL (one C4 model, many views) | The best C4 fit, but GitHub does not render it: images again, plus a Java tool. |
| D2 | Good-looking, but needs its own binary and is not rendered by GitHub either. |
| Python `diagrams` (Graphviz) for AWS | Official icons, but the Graphviz look was already rejected in M0, and it is hard to fine-tune. |
| Mermaid `architecture-beta` for AWS | GitHub does not load icon packs, so the AWS icons would be missing. |

## Consequences
- The diagrams can be reviewed in a pull request as text, and GitHub shows them without any build step.
- Semantic tests now read the sources: pseudonymization before the model, the LLM only talking to the orchestrator, real values never flowing straight from the trusted to the untrusted zone, the egress proxy as the only way out, the specialist's single read-only tool, the AWS shapes and groups, and the same nodes and arrows in both languages.
- CI parses every Mermaid file with the Mermaid CLI (`make diagrams-check`), because one bad character breaks a diagram on GitHub silently (journal M8 · 01).
- Mermaid's automatic layout gives less control than hand placement. A diagram that no longer reads well can be simplified or split.
- Exporting the AWS diagram needs draw.io desktop, outside the uv toolchain. The exported SVGs are committed, and a test checks that each one carries the labels of its language.
- Mermaid's look differs a little between GitHub and the site (fonts, default colours). The style uses only outlines, so both themes stay readable.
