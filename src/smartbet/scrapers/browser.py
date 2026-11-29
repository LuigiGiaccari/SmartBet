"""Fetch a site's own JSON API responses by loading its pages in a real browser.

Used for bookmakers whose APIs refuse plain HTTP clients (403): we open the
public page a person would open, and keep the JSON response the page itself
requests. No login, one page at a time, with a pause between pages.

Needs the optional extra: ``pip install -e ".[browser]"`` and
``playwright install chromium``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
from typing import Any


class CaptureError(RuntimeError):
    """The page loaded but the expected API response never arrived."""


async def capture_json(
    pages: list[tuple[str, str]],
    url_pattern: str,
    *,
    headless: bool = True,
    timeout_s: float = 30.0,
    settle_s: float = 3.0,
    pause_s: float = 2.0,
) -> list[dict[str, Any]]:
    """Open each ``(label, page_url)`` and return the matching JSON responses.

    Returns ``[{"competition": label, "response": <json>}, ...]``: for each
    page, the largest response whose URL matches ``url_pattern``. Pages where
    nothing matched are skipped; if *no* page matched, ``CaptureError``.
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise RuntimeError(
            'Playwright missing: pip install -e ".[browser]" && playwright install chromium'
        ) from exc

    pattern = re.compile(url_pattern)
    results: list[dict[str, Any]] = []
    failures: list[str] = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=headless)
        try:
            for i, (label, url) in enumerate(pages):
                if i:
                    await asyncio.sleep(pause_s)
                bodies: list[bytes] = []

                async def on_response(resp, bodies=bodies) -> None:  # noqa: ANN001
                    if pattern.search(resp.url) and resp.ok:
                        with contextlib.suppress(Exception):  # aborted / redirected
                            bodies.append(await resp.body())

                # fresh context per page: single-page apps skip the API call when
                # they navigate within an already-loaded session
                ctx = await browser.new_context(locale="it-IT", timezone_id="Europe/Rome")
                page = await ctx.new_page()
                page.on("response", on_response)
                try:
                    await page.goto(url, wait_until="domcontentloaded", timeout=timeout_s * 1000)
                    waited = 0.0
                    while not bodies and waited < timeout_s:
                        await asyncio.sleep(0.5)
                        waited += 0.5
                    await asyncio.sleep(settle_s)  # let related requests finish
                except Exception as exc:
                    failures.append(f"{label}: {exc}")
                finally:
                    await ctx.close()
                parsed = []
                for body in bodies:
                    try:
                        parsed.append((len(body), json.loads(body)))
                    except ValueError:
                        continue
                if parsed:
                    biggest = max(parsed, key=lambda t: t[0])[1]
                    results.append({"competition": label, "response": biggest})
                else:
                    failures.append(f"{label}: no response matching {url_pattern!r}")
        finally:
            await browser.close()
    if not results:
        raise CaptureError("; ".join(failures) or "nothing captured")
    return results
