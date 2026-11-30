# M9 · 02 — The documentation site in Brazilian Portuguese

- **Date:** 2026-11-30
- **Commits:** see `git log --grep pt-BR`
- **Lab challenge:** —

## Context
The project is about Brazilian personal data and the LGPD, and many of the people it is meant for read Portuguese first. The documentation site existed only in English.

## What was built
- A Portuguese version of every page of the site, at `/pt-BR/`, with a language switcher in the header.
- Portuguese versions of the eight HTML diagrams.
- Search that understands both languages.

## How it works
- `mkdocs-static-i18n` with the **suffix** layout: `security.md` is English, `security.pt-BR.md` is Portuguese, side by side. A page without a translation falls back to English.
- The navigation is translated in `mkdocs.yml` (`nav_translations`), so there is one `nav` for both languages.
- The diagram hook picks `site/diagrams/<name>.pt-BR.html` when the Portuguese site is being built, and the English file otherwise.

## Decisions
| Decision | Alternatives considered | Why |
|---|---|---|
| Suffix layout | A `pt-BR/` folder tree | Each translation sits next to its source, so a change to one page makes the missing update obvious. |
| Keep code, commands and trace chips in English | Translate them too | They are literal system output and identifiers; a reader must recognise them in the panel and the logs. |
| Translate the diagrams | Reuse the English ones | A Portuguese page with English diagrams reads as unfinished. |
| A faithful translation, nothing added | Rewriting the pages for Brazilian readers | The two versions must say the same thing, so a fix to one is a fix to both. |

## Problems and fixes
- **The panel GIF was missing on the Portuguese home page.** The page uses raw HTML with a relative path (`assets/img/…`), which under `/pt-BR/` points to a folder that doesn't exist. Fixed with `../assets/…`, and a script checked that every local link of the Portuguese build points to an existing file.
- **The English deploy page listed three vault users.** The `eraser` user from [M9 · 01](01-erasure-on-request.md) was missing there; it was added in both languages.

## Verification
- `mkdocs build --strict` passes and builds both languages.
- Every `src`/`href` in `site/build/pt-BR/` resolves to a file (0 broken).
- Spot checks: `<html lang="pt">`, `hreflang` alternates for both languages, translated navigation, Portuguese diagrams on the Portuguese pages and English ones on the English pages.

## Files
- `site/docs/**/*.pt-BR.md`: the ten translated pages.
- `site/diagrams/*.pt-BR.html`: the eight translated diagrams.
- `site/mkdocs.yml`: the i18n and search plugins, translated navigation.
- `site/hooks/diagrams.py`: picks the diagram for the language being built.
- `pyproject.toml`, `uv.lock`: `mkdocs-static-i18n` in the `docs` group.

## For the docs site
Nothing to add: the switcher in the header is the feature.

## Next
Keep both languages in step: any change to an English page or diagram needs the same change in its `.pt-BR` file.
