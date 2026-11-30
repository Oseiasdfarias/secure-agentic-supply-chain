# M8 · 01 — A documentation site that is never written twice

- **Date:** 2026-11-29
- **Commits:** the M8 range

## Context
The journal was kept from the first day so that the final documentation would have the real context of each step. M8 turns it into a site without copying it: the README, this journal and the ADRs stay the only sources.

## What was built
- `site/`: Astro + Starlight. The home page has the panel GIF and six cards. The sidebar has four groups:
  - *Start here*;
  - *How it works* (architecture and security, from the README);
  - *How it was built* (the journal, ordered by milestone and step);
  - *Decisions* (the ADRs).
- `site/scripts/sync-content.mjs`: generates every page before each build.
  - Links between `.md` files become site routes; `docs/img` becomes `/img`; anything else in the repository becomes a GitHub link.
  - Inside code nothing changes. In prose, a pseudonym such as `<PERSON_1>` is escaped, because Markdown would otherwise read it as an HTML tag and drop it.
  - The generated files are git-ignored.
- `site/scripts/check-links.mjs`: fails the build if an internal link or image doesn't resolve.
- `.github/workflows/docs.yml`: builds on pushes to `develop` and deploys with GitHub Pages' official actions.

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| Generate pages from the existing files | Copy the journal into the site | One source; a new journal entry appears on the next push |
| Starlight | Plain Astro, Docusaurus | Search, sidebar and dark mode come built in; Astro was the plan |
| Link check in the build | Trust the sync | Its first run caught a missing favicon on every page |

## Verification
- `npm run build`: 36 pages, and every internal link and image resolves.
- Pages checked visually in a local preview (home and a journal page).

## Next
Portfolio: add the project and keep six.
