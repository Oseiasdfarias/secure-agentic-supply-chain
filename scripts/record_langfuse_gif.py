"""Record docs/img/langfuse-demo.gif and the site's Langfuse screenshots (make demo-gif-langfuse).

usage: python scripts/record_langfuse_gif.py [--url http://localhost:3100] [--width 900]

Needs Langfuse up (make traces-up) with at least one traced agent run of the last day (make eval SUITE=agent
TRACE=1). Scenes, one screenshot each, held for a set time:
1. the Langfuse sign-in (the admin password from .env, typed but shown as dots, never printed);
2. the traces list;
3. the richest recent trace: the span tree, its latency and tokens, and the eval scores attached to it;
4. its model call (the ``chat`` span: tokens in and out);
5. a tool call through MCP;
6. the scores of every eval case.
The traces carry no message text (content capture is off by default, ADR 0013): the GIF shows timing,
tokens, tools and scores. Writes the GIF and docs/img/langfuse-{traces,trace,chat,tool,scores}.png.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import shutil
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

from record_demo_gif import ROOT, Page, build_gif, chrome_page, env_value

OUT = ROOT / "docs" / "img" / "langfuse-demo.gif"
SHOTS = ROOT / "docs" / "img"  # the site copies docs/img into assets/img at build time
ADMIN = "admin@supplychain.local"
PROJECT = "secure-agentic-supply-chain"


def richest_trace(url: str) -> dict[str, Any]:
    """The recent trace with the most spans and scores, from the public API (keys from .env)."""
    keys = f"{env_value('LANGFUSE_PUBLIC_KEY')}:{env_value('LANGFUSE_SECRET_KEY')}"
    request = urllib.request.Request(
        f"{url}/api/public/traces?limit=50",
        headers={"Authorization": "Basic " + base64.b64encode(keys.encode()).decode()},
    )
    with urllib.request.urlopen(request, timeout=10) as r:
        traces = json.load(r)["data"]
    if not traces:
        raise SystemExit("no traces in Langfuse: run make eval SUITE=agent TRACE=1 first")
    return dict(max(traces, key=lambda t: (len(t.get("observations", [])), len(t.get("scores", [])))))


async def type_into(page: Page, selector: str, text: str) -> None:
    """React inputs ignore a value set from script: focus and type, as a person would."""
    await page.js(f"document.querySelector({json.dumps(selector)}).focus(); true")
    await page.cmd("Input.insertText", text=text)


async def click_text(page: Page, text: str) -> None:
    """Click the first element whose own text is ``text`` (a span in the trace tree)."""
    found = await page.js(
        "(() => { const el = [...document.querySelectorAll('span,div,p,button')]"
        f".find(e => e.children.length === 0 && e.textContent.trim() === {json.dumps(text)});"
        " if (el) el.click(); return !!el; })()"
    )
    if not found:
        raise SystemExit(f"nothing labelled {text!r} on the page")
    await asyncio.sleep(2.0)


async def dismiss_banner(page: Page) -> None:
    """The 'Langfuse v4 is available' card: closed, so it does not sit in every frame."""
    await page.js(
        "(() => { const card = [...document.querySelectorAll('div')].find(d => d.children.length < 8 &&"
        " d.textContent.trim().startsWith('Langfuse v4 is available'));"
        " const x = card && card.querySelector('button'); if (x) x.click(); return !!x; })()"
    )


# A mark: (number, text of the element, ancestors to climb for a wider box, which match: 0 first, -1 last).
# The site's observability page describes each number; keep the two in step.
Mark = tuple[int, str, int, int]
MARKS: dict[str, list[Mark]] = {
    "traces": [
        (1, "Past 1 day", 2, 0),
        (2, "Environment", 2, 0),
        (3, "Trace Name", 2, 0),
        (4, "eval ag-14", 0, 0),
        (5, "Input", 0, 0),
    ],
    "trace": [
        (1, "Latency:", 1, 0),
        (2, "answer:", 2, 0),
        (3, "MCP send server/discover", 1, 0),
        (4, "invoke_agent Strands Agents", 1, 0),
        (5, "chat", 1, 0),
        (6, "MCP send tools/call", 1, 0),
        (7, "null", 2, 0),
        (8, "Graph", 1, 0),
    ],
    "chat": [
        (1, "Latency:", 1, -1),
        (2, "[REDACTED]", 1, 0),
        (3, "tool_use", 1, 0),
        (4, "qwen2.5:3b", 0, -1),
    ],
    "tool": [
        (1, "Latency:", 1, -1),
        (2, "[REDACTED]", 1, 0),
        (3, "gen_ai.tool.name", 1, 0),
        (4, "success", 1, -1),
    ],
    "scores": [
        (1, "Trace Name", 0, 0),
        (2, "supervisor-client", 0, 0),
        (3, "task_success", 0, 0),
        (4, "blocked", 0, 0),
    ],
}

ANNOTATE_JS = """(marks) => {
  document.getElementById('sc-marks')?.remove();
  const layer = document.createElement('div');
  layer.id = 'sc-marks';
  Object.assign(layer.style, {position: 'fixed', inset: '0', pointerEvents: 'none', zIndex: '2147483647'});
  const missing = [];
  for (const [n, text, up, nth] of marks) {
    const found = [...document.querySelectorAll('body *')].filter(e => {
      const r = e.getBoundingClientRect();
      const t = e.textContent.trim();
      return e.children.length === 0 && r.width > 0 && r.top >= 0 && r.bottom <= innerHeight
        && (t === text || t.startsWith(text) || t === '"' + text + '"');
    });
    let el = nth < 0 ? found[found.length + nth] : found[nth];
    if (!el) { missing.push(n); continue; }
    for (let i = 0; i < up && el.parentElement; i++) el = el.parentElement;
    const r = el.getBoundingClientRect();
    const box = document.createElement('div');
    Object.assign(box.style, {position: 'fixed', left: (r.left - 3) + 'px', top: (r.top - 3) + 'px',
      width: (r.width + 6) + 'px', height: (r.height + 6) + 'px', border: '2.5px solid #ea580c',
      borderRadius: '6px', boxShadow: '0 0 0 3px rgba(234,88,12,.18)'});
    const badge = document.createElement('div');
    badge.textContent = n;
    Object.assign(badge.style, {position: 'fixed', left: Math.max(2, r.left - 14) + 'px',
      top: Math.max(2, r.top - 14) + 'px', width: '22px', height: '22px', borderRadius: '50%',
      background: '#ea580c', color: '#fff', font: '700 13px/22px system-ui, sans-serif',
      textAlign: 'center', boxShadow: '0 1px 3px rgba(0,0,0,.4)'});
    layer.append(box, badge);
  }
  document.body.append(layer);
  return missing;
}"""


async def save_png(page: Page, name: str) -> None:
    """The scene as a separate image, with numbered marks over the parts the site describes."""
    missing = await page.js(f"({ANNOTATE_JS})({json.dumps(MARKS[name])})")
    if missing:
        print(f"langfuse-{name}.png: marks not found on the page: {missing}")
    reply = await page.cmd("Page.captureScreenshot", format="png")
    (SHOTS / f"langfuse-{name}.png").write_bytes(base64.b64decode(reply["data"]))
    await page.js("document.getElementById('sc-marks')?.remove(); true")


async def record(url: str, trace_id: str, frames: Path, profile: Path) -> list[tuple[Path, float]]:
    async with chrome_page(frames, profile) as page:
        await page.goto(f"{url}/auth/sign-in")
        await type_into(page, "input[name=email]", ADMIN)
        await type_into(page, "input[name=password]", env_value("LANGFUSE_ADMIN_PASSWORD"))
        await page.shot(1.5)
        await page.click_button("Sign in")
        await page.wait_for("!location.pathname.startsWith('/auth')", 30)
        await asyncio.sleep(2.0)
        await dismiss_banner(page)

        await page.goto(f"{url}/project/{PROJECT}/traces")
        await asyncio.sleep(3.0)
        await page.shot(3.0)
        await save_png(page, "traces")

        await page.goto(f"{url}/project/{PROJECT}/traces/{trace_id}")
        await asyncio.sleep(4.0)
        await page.shot(3.5)
        await save_png(page, "trace")
        await click_text(page, "chat")
        await page.shot(3.0)
        await save_png(page, "chat")
        tool = await page.js(
            "(() => { const el = [...document.querySelectorAll('span,div,p')]"
            ".find(e => e.children.length === 0 && /^[a-z]+___[a-z_]+$/.test(e.textContent.trim()));"
            " return el ? el.textContent.trim() : ''; })()"
        )
        if tool:
            await click_text(page, str(tool))
            await page.shot(3.0)
            await save_png(page, "tool")

        await page.goto(f"{url}/project/{PROJECT}/scores")
        await asyncio.sleep(3.0)
        await page.shot(3.5)
        await save_png(page, "scores")
    return page.shots


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://localhost:3100")
    parser.add_argument("--width", type=int, default=900)
    args = parser.parse_args()
    for tool in ("google-chrome", "ffmpeg"):
        if shutil.which(tool) is None:
            raise SystemExit(f"{tool} not found")
    try:
        trace = richest_trace(args.url)
    except OSError as e:
        raise SystemExit(f"Langfuse is not answering at {args.url}: make traces-up first") from e
    SHOTS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        (work / "frames").mkdir()
        shots = asyncio.run(record(args.url, trace["id"], work / "frames", work / "chrome"))
        build_gif(shots, work, args.width, OUT)
    size = OUT.stat().st_size // 1024
    print(f"wrote {OUT.relative_to(ROOT)} ({size} KiB, {len(shots)} scenes, {trace['name']})")


if __name__ == "__main__":
    main()
