# M8 · 01 — A documentation site that explains the system

- **Date:** 2026-11-30
- **Commits:** the M8 range

## Context
The first version was an Astro + Starlight site generated from the journal and the ADRs. Reviewing it, the user redirected: the site should **explain the project** to someone who wants to understand it (how it works, which technologies and agentic-AI techniques it uses, its security, and how to deploy it on AWS), without pointing at code or Markdown files. It should also be built with a tool made for library documentation, and look as minimal as the author's other project sites.

## What was built
- `site/`: **MkDocs Material**, ten pages written for readers:
  - Overview, How it works, Architecture, Agentic AI techniques, Security, Technologies;
  - AWS services, Deploy to AWS;
  - Run locally, Decisions and limitations.
- **Diagrams as site components (HTML and CSS), not images:** vertical tiers of large icon tiles inside labelled zones, with thick connectors that name the protocol. Their colours follow the light and dark themes. They cover:
  - the local and AWS architectures;
  - the trust zones;
  - the ten-step request flow;
  - agents, RAG and memory.

  A build hook (`site/hooks/diagrams.py`) inlines them, along with SVG icons from Material's icon set.
- **A few Mermaid diagrams** (defence in depth, identity, the vault, the guardrail pipeline, the network, the AWS provisioning order), vertical, compact and monochrome. Every block is validated with Mermaid 11 in a browser.
- **Visual language:** monochrome, Inter and Geist Mono, hairline borders, a centred hero with the lab challenges as a timeline of dots.
- `.github/workflows/docs.yml`: `mkdocs build --strict` and deployment with GitHub Pages' official actions on pushes to `develop`.

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| Explanatory pages written for readers | Pages generated from the journal | The journal records how it was built; readers need how it works |
| MkDocs Material | Astro Starlight, Sphinx, Docusaurus | The standard for Python library docs; search, themes and Mermaid built in |
| Diagrams in HTML/CSS | PNG exports | They follow the theme, stay sharp, and reflow on small screens |
| Vertical, tiered diagrams | Wide flowcharts | Wide diagrams shrank their text and icons until they were unreadable |

## Problems and fixes
- A `;` inside a Mermaid sequence message split the statement ("Syntax error in text"). That diagram became the HTML step flow, and all remaining blocks are parsed with Mermaid 11 before shipping.
- Material renders Mermaid in an isolated DOM, so page CSS can't style it: spacing and line width go in each diagram's `init` directive and `linkStyle`.
- Icon shortcodes inside raw HTML need `markdown` on every nesting level. The diagrams use a pre-Markdown hook instead.

## Verification
- `mkdocs build --strict`: no warnings or broken links.
- Every page checked in a browser, in both themes.

## Next
Portfolio: add the project and keep six.
