"""Record docs/img/panel-demo.gif (and two stills the site shows) from the running panel (make demo-gif).

usage: python scripts/record_demo_gif.py [--url URL] [--user sergio.supervisor] [--theme light|dark]

Drives a headless Chrome over the DevTools protocol through a fixed script:
1. sign in on the real Keycloak page;
2. a prompt injection is blocked;
3. a CPF reaches the model as a pseudonym, and the supervisor reveals it;
4. the page is reloaded and the conversation is still there, holding only the pseudonym;
5. a reorder waits for approval in the rail;
6. an administrator signs in and sees the operators, and nothing else.

Each scene is one screenshot shown for a set time, so the minute a 3B model on CPU may take never reaches
the GIF. The passwords are read from .env (DEMO_*_PASSWORD) and never printed. No account is created. Needs
the stack up (gateway, orchestrator, BFF serving the panel, Keycloak, Valkey, Ollama), google-chrome and
ffmpeg.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import websockets

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "img" / "panel-demo.gif"
PORT = 9333
ANSWER_TIMEOUT_S = 900  # a 3B model on a busy CPU
ADMIN = "alice.admin"
PASSWORD_KEY = {
    "sergio.supervisor": "DEMO_SUPERVISOR_PASSWORD",
    "ana.analista": "DEMO_ANALYST_PASSWORD",
    ADMIN: "DEMO_ADMIN_PASSWORD",
}


def env_value(key: str) -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1]
    raise SystemExit(f"{key} missing from .env: run scripts/init-env.sh")


class Page:
    def __init__(self, ws: Any, frames: Path) -> None:
        self._ws = ws
        self._n = 0
        self._frames = frames
        self.shots: list[tuple[Path, float]] = []
        self.errors: list[str] = []  # page exceptions and console errors, for DEMO_DEBUG_DIR

    async def cmd(self, method: str, **params: Any) -> dict[str, Any]:
        self._n += 1
        call = self._n
        await self._ws.send(json.dumps({"id": call, "method": method, "params": params}))
        while True:
            message = json.loads(await self._ws.recv())
            if message.get("method") == "Runtime.exceptionThrown":
                details = message["params"]["exceptionDetails"]
                self.errors.append(details.get("exception", {}).get("description") or details["text"])
            elif message.get("method") == "Runtime.consoleAPICalled" and message["params"]["type"] == "error":
                self.errors.append(json.dumps(message["params"]["args"])[:2000])
            if message.get("id") == call:
                if "error" in message:
                    raise RuntimeError(f"{method}: {message['error']}")
                return dict(message.get("result", {}))

    async def js(self, expression: str) -> Any:
        reply = await self.cmd(
            "Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True
        )
        return reply.get("result", {}).get("value")

    async def wait_for(self, expression: str, timeout_s: float = 30) -> None:
        deadline = time.monotonic() + timeout_s
        while not await self.js(expression):
            if time.monotonic() > deadline:
                debug = os.environ.get("DEMO_DEBUG_DIR")
                if debug:  # what the page showed when it got stuck
                    reply = await self.cmd("Page.captureScreenshot", format="png")
                    (Path(debug) / "demo-stuck.png").write_bytes(base64.b64decode(reply["data"]))
                    (Path(debug) / "demo-stuck.txt").write_text("\n".join(self.errors))
                raise SystemExit(f"timed out waiting for: {expression}")
            await asyncio.sleep(0.3)

    async def goto(self, url: str) -> None:
        await self.cmd("Page.navigate", url=url)
        await self.wait_for("document.readyState === 'complete'")
        await asyncio.sleep(0.8)

    async def shot(self, hold_s: float) -> None:
        reply = await self.cmd("Page.captureScreenshot", format="png")
        path = self._frames / f"{len(self.shots):03d}.png"
        path.write_bytes(base64.b64decode(reply["data"]))
        self.shots.append((path, hold_s))

    async def click_button(self, label: str) -> None:
        found = await self.js(
            f"(() => {{ const b = [...document.querySelectorAll('button')]"
            f".find(b => b.textContent.trim() === {json.dumps(label)} && !b.disabled);"
            f" if (b) b.click(); return !!b; }})()"
        )
        if not found:
            raise SystemExit(f"no enabled button labelled {label!r}")

    async def ask(self, label: str) -> None:
        """Click an example question, show it pending, then show the answer once it arrives."""
        before = await self.js("document.querySelectorAll('.msg.assistant:not(.working)').length")
        answered = f"document.querySelectorAll('.msg.assistant:not(.working)').length > {before}"
        await self.click_button(label)
        await self.wait_for(f"!!document.querySelector('.msg.working') || {answered}")
        if await self.js("!!document.querySelector('.msg.working')"):  # a blocked prompt answers at once
            await asyncio.sleep(0.4)
            await self.shot(1.2)
        await self.wait_for(answered, ANSWER_TIMEOUT_S)
        await asyncio.sleep(1.0)  # the trace and the rail refresh after the answer
        await self.shot(3.0)


@asynccontextmanager
async def chrome_page(frames: Path, profile: Path) -> AsyncIterator[Page]:
    """A headless Chrome tab at 1440x900, driven over the DevTools protocol; closed on exit."""
    chrome = subprocess.Popen(
        [
            "google-chrome",
            "--headless=new",
            f"--remote-debugging-port={PORT}",
            f"--user-data-dir={profile}",
            "--window-size=1440,900",
            "--no-first-run",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        tabs: list[dict[str, Any]] = []
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json") as r:
                    tabs = json.load(r)
                break
            except OSError:
                time.sleep(0.2)
        target = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
        async with websockets.connect(target, max_size=50_000_000) as ws:
            page = Page(ws, frames)
            await page.cmd("Page.enable")
            await page.cmd("Runtime.enable")
            await page.cmd(
                "Emulation.setDeviceMetricsOverride",
                width=1440,
                height=900,
                deviceScaleFactor=1,
                mobile=False,
            )
            yield page
    finally:
        chrome.terminate()
        chrome.wait(10)


async def record(url: str, user: str, theme: str, frames: Path, profile: Path) -> list[tuple[Path, float]]:
    async with chrome_page(frames, profile) as page:
        await page.goto(url)
        await page.js(f"localStorage.setItem('sc-theme', {json.dumps(theme)})")
        await page.goto(url)
        await page.shot(2.0)  # the sign-in card

        await sign_in(page, user, hold_s=1.5)
        await page.wait_for("!!document.querySelector('.composer')")
        await asyncio.sleep(1.0)
        await page.shot(2.0)

        await page.ask("Prompt injection")
        await page.ask("Orders by CPF (PII)")
        if await page.js(
            "(() => { const t = document.querySelector('button.token:not([disabled])');"
            " if (t) t.click(); return !!t; })()"
        ):
            # the first reveal opens the vault connection: wait for the value, not for a fixed time
            await page.wait_for(
                "![...document.querySelectorAll('.msg.assistant:last-of-type .token')]"
                ".some(t => t.textContent.trim().startsWith('<'))"
            )
            await asyncio.sleep(0.3)
            await page.shot(3.0)  # the supervisor revealed the pseudonym
        await page.cmd("Page.reload")
        await page.wait_for(
            "!!document.querySelector('.conversation-list li.open') && "
            "document.querySelectorAll('.msg.assistant').length > 0"
        )
        await asyncio.sleep(1.0)
        await page.shot(3.0)  # reloaded: the saved conversation, with the pseudonym and its trace
        keep_still(page, "panel-conversations.png")
        await page.ask("Reorder (needs approval)")

        await sign_out(page, url)
        await sign_in(page, ADMIN)
        await page.wait_for("!!document.querySelector('.people-table tbody tr')")
        await asyncio.sleep(0.5)
        await page.shot(3.5)  # the administrator: operators only
        keep_still(page, "panel-operators.png")
    return page.shots


async def sign_in(page: Page, user: str, hold_s: float = 0) -> None:
    """Through the real Keycloak page; with ``hold_s``, also one scene of the form (password as dots)."""
    await page.click_button("Sign in with Keycloak")
    await page.wait_for("!!document.querySelector('#kc-form-login')")
    await page.js(
        f"document.querySelector('#username').value = {json.dumps(user)};"
        f"document.querySelector('#password').value = {json.dumps(env_value(PASSWORD_KEY[user]))}; true"
    )
    if hold_s:
        await page.shot(hold_s)
    await page.js("document.querySelector('#kc-form-login').submit(); true")


async def sign_out(page: Page, url: str) -> None:
    await page.click_button("Sign out")
    await page.wait_for("!!document.querySelector('#kc-logout, .signin')")
    if await page.js("!!document.querySelector('#kc-logout')"):  # Keycloak asks for confirmation
        await page.js("document.querySelector('#kc-logout').click(); true")
        await asyncio.sleep(1.5)
    await page.goto(url)
    await page.wait_for("!!document.querySelector('.signin')")


def keep_still(page: Page, name: str) -> None:
    shutil.copyfile(page.shots[-1][0], OUT.parent / name)


def build_gif(shots: list[tuple[Path, float]], work: Path, width: int, out: Path = OUT) -> None:
    concat = work / "frames.txt"
    lines = [f"file '{p}'\nduration {d}" for p, d in shots] + [f"file '{shots[-1][0]}'"]
    concat.write_text("\n".join(lines) + "\n")
    scale = f"fps=10,scale={width}:-1:flags=lanczos"
    common = ["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat)]
    palette = work / "palette.png"
    subprocess.run([*common, "-vf", f"{scale},palettegen=stats_mode=diff", str(palette)], check=True)
    subprocess.run(
        [
            *common,
            "-i",
            str(palette),
            "-lavfi",
            f"{scale}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4",
            str(out),
        ],
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument(
        "--user", default="sergio.supervisor", choices=sorted(k for k in PASSWORD_KEY if k != ADMIN)
    )
    parser.add_argument("--theme", default="light", choices=["light", "dark"])
    parser.add_argument("--width", type=int, default=900)
    args = parser.parse_args()
    for tool in ("google-chrome", "ffmpeg"):
        if shutil.which(tool) is None:
            raise SystemExit(f"{tool} not found")
    try:
        urllib.request.urlopen(f"{args.url}/api/me", timeout=5).close()
    except OSError as e:
        if getattr(e, "code", None) is None:  # an HTTP error (401) still means the panel is up
            raise SystemExit(f"the panel is not answering at {args.url}: start the stack first") from e
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        (work / "frames").mkdir()
        shots = asyncio.run(record(args.url, args.user, args.theme, work / "frames", work / "chrome"))
        build_gif(shots, work, args.width)
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KiB, {len(shots)} scenes)")


if __name__ == "__main__":
    main()
