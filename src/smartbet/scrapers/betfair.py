"""Betfair Exchange (betfair.it) - reference ("sharp") prices.

Pinnacle is not reachable from Italy (pinnacle.com redirects to a parked
pinnacle.it), so the exchange is the reference. Notes: docs/bookmakers/betfair.md.

The public competition page loads ``readonly/v1/bymarket`` with the
``MATCH_ODDS`` market of every listed match; choosing "Under/Over 2.5 Goal"
(etc.) in the page's market dropdown loads that market for every match. We use
the best *back* price of each runner (what you could actually take); margin
removal then works as for a normal book.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, ClassVar

from smartbet.markets import Market
from smartbet.scrapers.base import RawEventOdds, RawOdds, Scraper, register
from smartbet.scrapers.browser import Step, capture_json

BASE = "https://www.betfair.it/exchange/plus/it/calcio"
DRAW_NAMES = {"pareggio", "the draw", "draw", "x"}
OU_LINES = (1.5, 2.5, 3.5)  # Betfair market types OVER_UNDER_15 / _25 / _35


def ou_line(market_type: str) -> float | None:
    """``"OVER_UNDER_25"`` -> 2.5."""
    m = re.fullmatch(r"OVER_UNDER_(\d)(\d)", market_type)
    return float(f"{m[1]}.{m[2]}") if m else None


def market_step(market_type: str) -> Step:
    """Choose ``market_type`` (e.g. ``"OVER_UNDER_25"``) in the page's market dropdown.

    The option is clicked by its value with a DOM event, so it works whether or
    not the dropdown is open (the page has several dropdowns and hidden copies).
    """

    async def step(page: Any) -> None:
        option = page.locator(f'bf-option[value="{market_type}"] span.option-list-item')
        await option.first.dispatch_event("click", timeout=10_000)

    return step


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
    steps: ClassVar[list[tuple[str, Step]]] = [
        (f"OU_{line:g}", market_step(f"OVER_UNDER_{line * 10:.0f}")) for line in OU_LINES
    ]

    async def fetch(self) -> list[RawEventOdds]:
        views = await capture_json(
            self.pages, self.api_pattern, headless=self.headless, steps=self.steps
        )
        return self.parse(views)

    def parse(self, payload: list[dict[str, Any]]) -> list[RawEventOdds]:
        """``payload``: views from ``capture_json``; one event may be in several."""
        events: dict[str, RawEventOdds] = {}
        for page in payload:
            for et in page["response"].get("eventTypes") or []:
                for node in et.get("eventNodes") or []:
                    ev = self._parse_event(page["competition"], node)
                    if ev is None:
                        continue
                    if ev.external_id in events:
                        events[ev.external_id].odds += ev.odds
                    else:
                        events[ev.external_id] = ev
        return [e for e in events.values() if e.odds]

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
            if state.get("status") != "OPEN" or state.get("inplay"):
                continue
            market_type = (m.get("description") or {}).get("marketType", "")
            if market_type == "MATCH_ODDS":
                odds = self._match_odds(m, home, away)
            elif (line := ou_line(market_type)) is not None:
                odds = self._over_under(m, line)
            else:
                continue
            out.odds += odds
        return out

    @staticmethod
    def _best_back(runner: dict[str, Any]) -> float | None:
        backs = (runner.get("exchange") or {}).get("availableToBack") or []
        if (runner.get("state") or {}).get("status") != "ACTIVE" or not backs:
            return None
        price = float(max(b["price"] for b in backs))
        return price if price > 1.0 else None

    def _match_odds(self, m: dict[str, Any], home: str, away: str) -> list[RawOdds]:
        odds = []
        for r in m.get("runners") or []:
            name = ((r.get("description") or {}).get("runnerName") or "").strip()
            sel = {home: "1", away: "2"}.get(name, "X" if name.lower() in DRAW_NAMES else None)
            price = self._best_back(r)
            if sel and price:
                odds.append(RawOdds(Market.M1X2, sel, price))
        return odds if len(odds) == 3 else []  # incomplete market is useless as a reference

    def _over_under(self, m: dict[str, Any], line: float) -> list[RawOdds]:
        odds = []
        for r in m.get("runners") or []:
            name = ((r.get("description") or {}).get("runnerName") or "").strip().lower()
            sel = next((s.upper() for s in ("under", "over") if name.startswith(s)), None)
            price = self._best_back(r)
            if sel and price:
                odds.append(RawOdds(Market.OU, sel, price, line))
        return odds if len(odds) == 2 else []
