# M0 · 03 — Diagrams v2: HTML/CSS + ELK.js

- **Date:** 2026-11-29
- **Commits:** `c0c0de6..48c6722`
- **Lab challenge:** —

## Context
The Graphviz diagrams were correct but did not look as good as the lab's diagram. The user asked for something more modern, built with HTML and CSS.

## What was built
- **A throwaway spike** of the AWS diagram, rendered as a dark HTML page and laid out by ELK.js. The user approved it and asked for thicker arrows.
- **The final version, with no Python involved:**
  - each diagram is a data file, [`docs/diagrams/models/<name>.js`](../../diagrams/models/), which sets `window.MODEL` (zones, nodes, edges);
  - one page, [`docs/diagrams/view.html`](../../diagrams/view.html), renders any model: `view.html?d=request-flow`;
  - [`scripts/render-diagrams.sh`](../../../scripts/render-diagrams.sh) turns each page into a PNG with headless Chrome.

## How it works
1. `view.html` reads `?d=<name>` and loads `models/<name>.js`, then checks that ids are unique and that every edge points to a known node.
2. It converts the model into an ELK graph and runs the `layered` algorithm with `hierarchyHandling: INCLUDE_CHILDREN` (zones are compound nodes), `edgeRouting: ORTHOGONAL` and `mergeEdges`.
3. It draws:
   - zones as absolutely positioned `div`s;
   - nodes as cards (icon tile, label, A–F badge);
   - edges as SVG paths with rounded corners and 2.6 px strokes;
   - labels as "pill" `div`s at the positions ELK computed.
4. It writes `data-size="WxH"` on `<body>` when it is done.
5. The render script runs Chrome twice:
   - `--dump-dom` with a huge window reads `data-size`;
   - `--screenshot` at that exact size, at 1.5× scale, writes the PNG.

   This avoids cropping or empty margins.

Edges styled `back` (results flowing upstream) are given to ELK reversed and drawn forward. That keeps the main flow acyclic, so it reads left to right.

## Decisions
| Decision | Alternatives | Why |
|---|---|---|
| ELK.js layered + orthogonal routing | Hand-placed CSS grid; Mermaid; Graphviz | Automatic layout that handles nested zones and right-angle edges, and looks modern. |
| Models as data in `.js` (`window.MODEL = {json}`) | Python model; `fetch()` of JSON | Works from `file://` without a server, and tests can still parse it as JSON. |
| ELK.js vendored (v0.9.3, EPL-2.0) | CDN | Offline and reproducible. |
| Icons vendored, with sources documented | Depend on the `diagrams` package at render time | Removes a Python dependency. Licenses are listed in `docs/diagrams/icons/README.md`. |

## Problems and fixes
- **The first spike was too wide, and an edge bundle came out of the orchestrator.** Fixed with smaller node boxes, `mergeEdges`, and exact-size screenshots.
- **The request flow became confusing because of back edges.** Fixed with the reversed-layout trick.
- **The LLM still sits left of the orchestrator zone**, because that zone contains steps both before and after the LLM. This was accepted as readable: the red "pseudonymized text only" edge marks the boundary.
- **Graphviz `.dot` parsing in tests was brittle** (unquoted ids and labels). It no longer matters, because the tests read the JSON models directly.

## Verification
- `tests/test_diagram_models.py` checks model consistency and that every icon file exists.
- `tests/test_diagram_semantics.py` checks the security story, reading the models.
- `tests/test_render.py` checks that all PNGs are rendered only into the output directory, and that a missing browser gives a clear message.
- The suite now runs in ~10 s, against ~70 s with Python rendering.

## Files
- `docs/diagrams/view.html`
- `docs/diagrams/models/*.js`
- `docs/diagrams/icons/`
- `docs/diagrams/vendor/elk.bundled.js`
- `scripts/render-diagrams.sh`

## For the docs site
- **Embed `view.html` live in the Astro site.** It already works as a static page, so the diagrams can be interactive there.
- Show a before/after: Graphviz v1 next to HTML v2.

## Next
Synthetic data (entry 04).
