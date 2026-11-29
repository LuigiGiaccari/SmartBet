"""Betfair Exchange (betfair.it) - reference ("sharp") prices.

Pinnacle is not reachable from Italy (pinnacle.com redirects to a parked
pinnacle.it), so the exchange is the reference. Notes: docs/bookmakers/betfair.md.

The public competition page loads ``readonly/v1/bymarket`` with the
``MATCH_ODDS`` market of every listed match. We use the best *back* price of
each runner (what you could actually take); margin removal then works as for
a normal book. Only 1X2 is on the listing page.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, ClassVar

from smartbet.markets import Market
from smartbet.scrapers.base import RawEventOdds, RawOdds, Scraper, register
from smartbet.scrapers.browser import capture_json

BASE = "https://www.betfair.it/exchange/plus/it/calcio"
DRAW_NAMES = {"pareggio", "the draw", "draw", "x"}


@register
class BetfairScraper(Scraper):
    name = "betfair"
    is_reference = True
    pages: ClassVar[list[tuple[str, str]]] = [
        ("Serie A", f"{BASE}/serie-a-scommesse-81"),
        ("Premier League", f"{BASE}/premier-league-scommesse-10932509"),
    ]
    api_pattern: ClassVar[str] = r"/readonly/v1/bymarket\?.*currencyCode="
    headless: ClassVar[bool] = True

    async def fetch(self) -> list[RawEventOdds]:
        return self.parse(await capture_json(self.pages, self.api_pattern, headless=self.headless))

    def parse(self, payload: list[dict[str, Any]]) -> list[RawEventOdds]:
        out: list[RawEventOdds] = []
        for page in payload:
            for et in page["response"].get("eventTypes") or []:
                for node in et.get("eventNodes") or []:
                    ev = self._parse_event(page["competition"], node)
                    if ev and ev.odds:
                        out.append(ev)
        return out

    def _parse_event(self, competition: str, node: dict[str, Any]) -> RawEventOdds | None:
        info = node.get("event") or {}
        try:
            home, away = (
                s.strip() for s in re.split(r"\s+-\s+", info["eventName"].strip(), maxsplit=1)
            )
        except (KeyError, ValueError):
            return None
        out = RawEventOdds(
            bookmaker=self.name,
            external_id=str(node["eventId"]),
            competition=competition,
            home=home,
            away=away,
            kickoff_utc=datetime.fromisoformat(info["openDate"].replace("Z", "+00:00")),
        )
        for m in node.get("marketNodes") or []:
            state = m.get("state") or {}
            if (m.get("description") or {}).get("marketType") != "MATCH_ODDS":
                continue
            if state.get("status") != "OPEN" or state.get("inplay"):
                continue
            for r in m.get("runners") or []:
                name = ((r.get("description") or {}).get("runnerName") or "").strip()
                if name.lower() in DRAW_NAMES:
                    sel = "X"
                elif name == home:
                    sel = "1"
                elif name == away:
                    sel = "2"
                else:
                    continue
                backs = (r.get("exchange") or {}).get("availableToBack") or []
                if (r.get("state") or {}).get("status") == "ACTIVE" and backs:
                    price = max(b["price"] for b in backs)
                    if price > 1.0:
                        out.odds.append(RawOdds(Market.M1X2, sel, float(price)))
        if len({o.selection for o in out.odds}) < 3:
            out.odds = []  # incomplete market is useless as a reference
        return out
