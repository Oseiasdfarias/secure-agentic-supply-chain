# M9 · 03 — One set of diagrams, compact for the README

- **Date:** 2026-11-30
- **Commits:** see `git log --grep "compact"`
- **Lab challenge:** —

## Context
The project had two diagram styles. The README used four PNGs from the M0 pipeline (data models laid out by ELK.js in `docs/diagrams/view.html`). The documentation site, from M8 on, used newer HTML/CSS diagrams in `site/diagrams/`, with icons, zones as rounded boxes and a light and a dark theme. The README looked older than the site, and the two could drift apart. The site's diagrams were also tall: rendered as they are, the request flow was more than 2,000 pixels high.

## What was built
- `scripts/render_diagrams.py`: renders every site diagram to a **compact** PNG, light and dark, with headless Chrome (`make diagrams`).
- A README restructured around the eight diagrams, each in a `<picture>` that GitHub switches with the reader's theme.
- New tests for the HTML diagrams; the M0 pipeline removed (models, `view.html`, vendored ELK.js, `render-diagrams.sh` and its tests).

## How it works
1. The script loads the site's own hook (`site/hooks/diagrams.py`) to resolve `{{icon:…}}` and `{{logo:…}}`, so the README and the site show the same diagram.
2. Each diagram goes into a page with the site's `diagrams.css` plus a **compact layer**: a 1,240 px canvas instead of the site's column, tighter spacing, nodes kept side by side, and the numbered steps in two columns.
3. Chrome renders the page once to measure it (the page writes its size into the DOM), then again to screenshot it at exactly that size, at 1.5× for sharp text.
4. The same runs with the dark scheme (`<name>-dark.png`, on GitHub's dark background).

Heights went from 2,168 to 873 px (request flow) and from 2,062 to 1,148 px (local architecture).

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| The site's HTML diagrams are the only source | Keep the ELK models for the README | Two styles of the same diagram drift apart; one source can't. |
| A compact CSS layer only at render time | Change the site's diagrams | The site has room for the tall layout; the README needs short images. |
| Light and dark PNGs with `<picture>` | One image with a neutral background | A white image on GitHub's dark theme glares. |
| Tests read the HTML | Keep data models for semantic tests | The HTML is what readers see, so it is what must tell the right story. |

## Problems and fixes
- **Trust zones overflowed the canvas.** Keeping nodes side by side (`flex-wrap: nowrap`) pushed the trusted zone's third node out of the image. Wrapping is allowed again inside column zones (`.dg-cols`).
- **Stacked nodes touched** in the memory diagram once the spacing was tightened; a 6 px gap between consecutive nodes in a zone fixed it.
- **CI needs the icon set.** The hook takes Material's icons from `mkdocs-material`, which is in the `docs` group, so CI now runs `uv sync --locked --group docs`.

## Verification
- `tests/test_diagrams.py`: every diagram has a Portuguese twin with the same icons, node count and zones; the request flow pseudonymizes before the agent loop and guards both ends; the LLM is in the untrusted zone and the vault and the reveal in the trusted one; the egress proxy is the only node in the egress zone; the specialist's only tool is read-only.
- `tests/test_render.py`: light and dark PNGs land only in the output folder and are much wider than tall; an unknown name and a missing browser fail with a clear message.
- `tests/test_readme.py`: the README shows every diagram in both themes, and every image path exists.
- `make check`: 605 tests pass. `mkdocs build --strict` passes.

## Files
- `scripts/render_diagrams.py`: the renderer and its compact layer.
- `docs/img/*.png`: 8 diagrams × 2 themes.
- `README.md`: new sections (How it works; Agents, RAG and memory; Diagrams), stale facts fixed.
- `tests/test_diagrams.py`, `tests/test_render.py`, `tests/test_readme.py`.
- `Makefile`, `.github/workflows/ci.yml`, `docs/design.md`, `docs/diagrams/icons/README.md`.

## For the docs site
Nothing new: the site already shows these diagrams at full size.

## Next
When a diagram changes in `site/diagrams/`, change its `.pt-BR.html` twin and run `make diagrams`.
