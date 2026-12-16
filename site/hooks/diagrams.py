"""Diagrams and inline SVG icons, resolved before Markdown runs.

{{diagram:name}}          -> site/diagrams/name.mmd as a Mermaid block (Material renders it in the
                             reader's theme), or, when there is no .mmd, docs/img/name.svg and
                             name-dark.svg exported from draw.io (one per theme); on a translated build,
                             name.<locale>.mmd or name-<locale>.svg when it exists
{{icon:material/robot}}   -> the SVG of that icon from Material's icon set (inherits the text colour)
{{logo:aws-ml-bedrock}}   -> <img> of a project icon (docs/diagrams/icons/<name>.png), path-independent
"""

import html
import re
from pathlib import Path
from urllib.parse import urlsplit

import material

ICONS = Path(material.__file__).parent / "templates" / ".icons"
DIAGRAMS = Path(__file__).resolve().parents[1] / "diagrams"
TOKEN = re.compile(r"\{\{(diagram|icon|logo):([a-z0-9/_-]+)\}\}")


def _svg(name: str) -> str:
    svg = (ICONS / f"{name}.svg").read_text()
    return svg.replace("<svg ", '<svg class="dg-svg" aria-hidden="true" ', 1)


IMAGES = Path(__file__).resolve().parents[2] / "docs" / "img"


def _localized(folder: Path, name: str, suffix: str, locale: str | None) -> Path:
    translated = folder / f"{name}.{locale}{suffix}"
    return translated if locale and translated.is_file() else folder / f"{name}{suffix}"


def _diagram(name: str, base: str, locale: str | None) -> str:
    """The HTML that Material's Mermaid support picks up (also inside raw HTML blocks), or two images."""
    source = _localized(DIAGRAMS, name, ".mmd", locale)
    if source.is_file():
        return f'<pre class="mermaid"><code>{html.escape(source.read_text().strip())}</code></pre>'
    # images are named name-<locale>.svg: mkdocs-static-i18n would move a name.<locale>.svg
    translated = IMAGES / f"{name}-{locale}.svg"
    light = translated if locale and translated.is_file() else IMAGES / f"{name}.svg"
    if not light.is_file():
        raise FileNotFoundError(f"no diagram named {name!r}")
    dark = light.with_name(light.stem + "-dark.svg")
    url = f"{base}assets/img/"
    return (  # each image opens the full-size SVG
        f'<p><a href="{url}{light.name}"><img class="dg-image" src="{url}{light.name}#only-light" alt=""></a>'
        f'<a href="{url}{dark.name}"><img class="dg-image" src="{url}{dark.name}#only-dark" alt=""></a></p>'
    )


def _resolve(text: str, base: str, locale: str | None = None) -> str:
    def sub(m: re.Match[str]) -> str:
        kind, name = m.groups()
        if kind == "diagram":
            return _diagram(name, base, locale)
        if kind == "icon":
            return _svg(name)
        return f'<img src="{base}assets/icons/{name}.png" alt="">'

    return TOKEN.sub(sub, text)


def on_page_markdown(markdown, page, config, files):
    base = urlsplit(config["site_url"] or "/").path or "/"
    locale = getattr(page.file, "locale_alternate_of", None)  # the language being built (mkdocs-static-i18n)
    return _resolve(markdown, base if base.endswith("/") else base + "/", locale)
