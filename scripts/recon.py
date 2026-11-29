"""Record a bookmaker's hidden JSON API traffic with a real browser.

Run this FROM ITALY (Italian bookmaker sites block foreign IPs):

    pip install -e ".[browser]"
    playwright install chromium
    python scripts/recon.py sisal

A Chrome window opens on the bookmaker's site. Accept cookies, then browse
like a normal user for a couple of minutes:

  1. open Calcio -> Serie A (the list of matches with 1X2 odds);
  2. open one or two single matches (all markets);
  3. open Premier League too.

Close the window (or wait for the timer). Every JSON response the site loaded
is saved in ``recon/<bookmaker>/``, plus an ``index.md`` ranking them by how
much they look like odds data. Commit and push the folder: the scraper gets
written from those files.

Privacy: cookies and auth headers are redacted, and you don't need to log in.
Don't log in during recon.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

START_URLS = {
    "sisal": "https://www.sisal.it/scommesse-matchpoint",
    "snai": "https://www.snai.it/sport",
    "eurobet": "https://www.eurobet.it/it/scommesse/",
    "goldbet": "https://www.goldbet.it/scommesse/sport",
    "lottomatica": "https://www.lottomatica.it/scommesse",
    "planetwin365": "https://www.planetwin365.it/",
    "betflag": "https://www.betflag.it/sport",
    "pinnacle": "https://www.pinnacle.com/it/soccer/italy-serie-a/matchups/",
    "betfair": "https://www.betfair.it/exchange/plus/it/calcio-scommesse-1",
}

# Decimal odds look like 1.85, 3.4, 12.50 ... (JSON often drops trailing zeros)
ODDS_LIKE = re.compile(r"(?<![\d.])(?:[1-9]|[1-9]\d)\.\d{1,2}(?![\d.])")
SENSITIVE = ("cookie", "authorization", "token", "auth", "session", "csrf", "xsrf", "secret")
MAX_BODY = 5_000_000  # bytes; bigger responses are listed but not saved
SKIP_HOSTS = (
    "google", "doubleclick", "facebook", "hotjar", "criteo", "tiktok", "bing.com",
    "onetrust", "cookielaw", "newrelic", "nr-data", "sentry", "datadog", "segment",
)  # fmt: skip


def redact(headers: dict[str, str]) -> dict[str, str]:
    return {
        k: ("<redacted>" if any(s in k.lower() for s in SENSITIVE) else v)
        for k, v in headers.items()
    }


def odds_score(text: str) -> int:
    return len(ODDS_LIKE.findall(text))


def write_index(out: Path, records: list[dict]) -> None:
    (out / "index.json").write_text(
        json.dumps(records, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    ranked = sorted(records, key=lambda r: r["odds_like_numbers"], reverse=True)
    lines = [
        f"# Recon: {out.name}",
        "",
        f"{len(records)} JSON responses captured. Ranked by number of odds-like values.",
        "",
        "| # | file | odds-like | KB | method | url |",
        "|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(ranked, 1):
        url = r["url"] if len(r["url"]) < 140 else r["url"][:137] + "..."
        lines.append(
            f"| {i} | {r['file'] or '(too big)'} | {r['odds_like_numbers']} | "
            f"{r['bytes'] // 1024} | {r['method']} | `{url}` |"
        )
    (out / "index.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("bookmaker", help=f"name, e.g. one of: {', '.join(START_URLS)}")
    parser.add_argument("--url", help="start URL (default: known page for the bookmaker)")
    parser.add_argument("--seconds", type=int, default=240, help="max recording time")
    parser.add_argument("--min-bytes", type=int, default=300, help="ignore tiny responses")
    parser.add_argument("--out", default="recon", help="output folder")
    parser.add_argument("--headless", action="store_true", help="no window (for testing)")
    parser.add_argument("--browser-path", help="custom Chromium/Chrome executable")
    parser.add_argument(
        "--visit",
        action="append",
        default=[],
        help="page to open automatically after the start URL (repeatable); "
        "when given, the browser closes after the last page instead of waiting",
    )
    parser.add_argument("--dwell", type=int, default=12, help="seconds per --visit page")
    args = parser.parse_args(argv)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print('Playwright missing: pip install -e ".[browser]" && playwright install chromium')
        return 1

    url = args.url or START_URLS.get(args.bookmaker)
    if not url:
        parser.error(f"no known start URL for {args.bookmaker!r}; pass --url")
    out = Path(args.out) / args.bookmaker
    out.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []
    seen: set[tuple[str, str, int]] = set()

    def on_response(resp) -> None:  # noqa: ANN001 (playwright type)
        try:
            record_response(resp)
        except Exception as exc:  # never let one response stop the capture
            print(f"  ! skipped {resp.url[:100]}: {exc}")

    def record_response(resp) -> None:  # noqa: ANN001
        req = resp.request
        if req.resource_type not in ("xhr", "fetch"):
            return
        if any(h in (urlparse(req.url).hostname or "") for h in SKIP_HOSTS):
            return
        try:
            body = resp.body()
        except Exception:  # redirects, aborted requests
            return
        if len(body) < args.min_bytes:
            return
        text = body.decode("utf-8", "replace")
        try:
            data = json.loads(text)
        except ValueError:
            return
        key = (req.method, req.url, len(body))
        if key in seen:  # identical polling responses
            return
        seen.add(key)
        n = len(records) + 1
        fname = f"{n:03d}.json" if len(body) <= MAX_BODY else None
        if fname:
            (out / fname).write_text(
                json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8"
            )
        records.append(
            {
                "file": fname,
                "url": req.url,
                "method": req.method,
                "status": resp.status,
                "bytes": len(body),
                "odds_like_numbers": odds_score(text),
                "request_headers": redact(req.headers),
                "post_data": req.post_data,
            }
        )
        print(
            f"  [{n:3d}] {odds_score(text):5d} odds-like  {req.method} {req.url[:110]}", flush=True
        )

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=args.headless, executable_path=args.browser_path or None
        )
        ctx = browser.new_context(locale="it-IT", timezone_id="Europe/Rome")
        page = ctx.new_page()
        page.on("response", on_response)
        print(f"Opening {url}\nBrowse Serie A, a single match, then Premier League.")
        print(f"Close the window when done (max {args.seconds}s).\n")
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        except Exception as exc:
            print(f"Could not open the page: {exc}\n(Are you on an Italian connection?)")
        for visit in args.visit:
            print(f"Visiting {visit}")
            try:
                page.goto(visit, wait_until="domcontentloaded", timeout=60_000)
                for _ in range(args.dwell):
                    page.mouse.wheel(0, 800)
                    page.wait_for_timeout(1000)
            except Exception as exc:
                print(f"  failed: {exc}")
        deadline = time.monotonic() + (0 if args.visit else args.seconds)
        try:
            while time.monotonic() < deadline and not page.is_closed():
                page.wait_for_timeout(500)
        except Exception:
            pass  # window closed by the user
        with contextlib.suppress(Exception):
            browser.close()

    write_index(out, records)
    best = max((r["odds_like_numbers"] for r in records), default=0)
    print(f"\nSaved {len(records)} responses to {out}/ (see index.md).")
    if best < 20:
        print("Few odds-like values found: did the odds pages load? Try again, browsing more.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
