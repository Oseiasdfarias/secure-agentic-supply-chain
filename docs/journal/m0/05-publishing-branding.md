# M0 · 05 — Publishing: GitHub repo, logo and badges

- **Date:** 2026-11-29
- **Commits:** `5a4bfd4..5e64a3c`
- **Lab challenge:** —

## Context
M0 was complete, and the project became a public portfolio repository.

## What was built
- **The public repository** [Oseiasdfarias/secure-agentic-supply-chain](https://github.com/Oseiasdfarias/secure-agentic-supply-chain). It was created with `gh` and has a description and topics.
  - Only `develop` was pushed, and it is the default branch. The author's rules forbid pushing to `main`.
- **Pre-publish checks** over the whole history:
  - no `.env`, key or credential files;
  - no secret patterns (AWS, OpenAI, GitHub, private keys);
  - no AI attribution in commits.
- **A logo**, in [`docs/brand/`](../../brand/): a shield (security) holding a three-agent graph joined to a padlock (privacy), in the diagrams' palette. It comes in light and dark versions, which the README switches with `<picture>`, plus `mark.svg` for icons.
- **A README header** in the style of the author's other repositories:
  - centred `for-the-badge` tech badges;
  - the logo and tagline;
  - flat status badges (license, milestone, synthetic data, LGPD, OWASP);
  - a "•"-separated navigation line.

## Decisions
| Decision | Alternatives | Why |
|---|---|---|
| Public from M0 | Private until M1 | The author's choice. The design and diagrams already make a portfolio piece. |
| Commit email kept as is | Rewrite to the GitHub noreply address | The author was told the email would become public and kept it. |
| Badges without logos for AWS, OpenAI and Valkey | Custom data-URI logos | shields.io has no simple-icons slug for these (checked). |

## Verification
- Badge rendering was checked with curl against shields.io, including `·`, `%` and parentheses.
- The logo was previewed on light and dark backgrounds and at 32 px.

## For the docs site
- Reuse the logo and palette as the site theme, so the site matches the diagrams.

## Next
- M1, the MCP tools server.
- The journal convention starts here: every step adds an entry.
