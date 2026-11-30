"""HTML/CSS diagrams and inline SVG icons, resolved before Markdown runs.

{{diagram:name}}          -> the contents of site/diagrams/name.html (tokens inside are resolved too);
                             on a translated build, name.<locale>.html when it exists (name.pt-BR.html)
{{icon:material/robot}}   -> the SVG of that icon from Material's icon set (inherits the text colour)
{{logo:aws-ml-bedrock}}   -> <img> of a project icon (docs/diagrams/icons/<name>.png), path-independent
"""

import re
from pathlib import Path
from urllib.parse import urlsplit

import material

ICONS = Path(material.__file__).parent / "templates" / ".icons"
DIAGRAMS = Path(__file__).resolve().parents[1] / "diagrams"
MAX_DEPTH = 2  # a diagram may include another, not more
TOKEN = re.compile(r"\{\{(diagram|icon|logo):([a-z0-9/_-]+)\}\}")


def _svg(name: str) -> str:
    svg = (ICONS / f"{name}.svg").read_text()
    return svg.replace("<svg ", '<svg class="dg-svg" aria-hidden="true" ', 1)


def _diagram(name: str, locale: str | None) -> Path:
    translated = DIAGRAMS / f"{name}.{locale}.html"
    return translated if locale and translated.is_file() else DIAGRAMS / f"{name}.html"


def _resolve(text: str, base: str, locale: str | None = None, depth: int = 0) -> str:
    def sub(m: re.Match[str]) -> str:
        kind, name = m.groups()
        if kind == "diagram":
            if depth > MAX_DEPTH:
                raise ValueError("diagrams nested too deep")
            return _resolve(_diagram(name, locale).read_text(), base, locale, depth + 1)
        if kind == "icon":
            return _svg(name)
        return f'<img src="{base}assets/icons/{name}.png" alt="">'

    return TOKEN.sub(sub, text)


def on_page_markdown(markdown, page, config, files):
    base = urlsplit(config["site_url"] or "/").path or "/"
    locale = getattr(page.file, "locale_alternate_of", None)  # the language being built (mkdocs-static-i18n)
    return _resolve(markdown, base if base.endswith("/") else base + "/", locale)
