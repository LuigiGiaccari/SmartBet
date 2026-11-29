"""Goldbet (goldbet.it) - Italian book. Notes: docs/bookmakers/goldbet.md.

The competition page loads ``getOverviewEventsAams``: events in ``leo``, each
with markets in ``mmkW``. Odds are decimal (``ov``; ``0.0`` = not offered).
Kickoffs (``ed``, ``"29-11-2026 20:45"``) are Italian local time.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, ClassVar
from zoneinfo import ZoneInfo

from smartbet.markets import Market
from smartbet.scrapers.base import RawEventOdds, RawOdds, Scraper, register
from smartbet.scrapers.browser import capture_json

ROME = ZoneInfo("Europe/Rome")
BASE = "https://www.goldbet.it/scommesse/sport/calcio"

# market name (mn) -> (market, {selection name (sn): canonical selection})
MARKETS: dict[str, tuple[Market, dict[str, str]]] = {
    "1X2": (Market.M1X2, {"1": "1", "X": "X", "2": "2"}),
    "U/O": (Market.OU, {"U": "UNDER", "O": "OVER"}),
    "GG/NG": (Market.BTTS, {"GG": "YES", "NG": "NO"}),
}


def parse_kickoff(text: str) -> datetime:
    return datetime.strptime(text, "%d-%m-%Y %H:%M").replace(tzinfo=ROME).astimezone(UTC)


@register
class GoldbetScraper(Scraper):
    name = "goldbet"
    pages: ClassVar[list[tuple[str, str]]] = [
        ("Serie A", f"{BASE}/italia/serie-a"),
        ("Premier League", f"{BASE}/inghilterra/premier-league"),
    ]
    api_pattern: ClassVar[str] = r"/api/sport/pregame/getOverviewEventsAams/"
    headless: ClassVar[bool] = False  # the site refuses headless browsers

    async def fetch(self) -> list[RawEventOdds]:
        return self.parse(await capture_json(self.pages, self.api_pattern, headless=self.headless))

    def parse(self, payload: list[dict[str, Any]]) -> list[RawEventOdds]:
        out: list[RawEventOdds] = []
        for page in payload:
            for ev in page["response"].get("leo") or []:
                parsed = self._parse_event(page["competition"], ev)
                if parsed and parsed.odds:
                    out.append(parsed)
        return out

    def _parse_event(self, competition: str, ev: dict[str, Any]) -> RawEventOdds | None:
        if ev.get("ia"):  # live
            return None
        try:
            home, away = (s.strip() for s in re.split(r"\s+-\s+", ev["en"].strip(), maxsplit=1))
        except ValueError:
            return None
        out = RawEventOdds(
            bookmaker=self.name,
            external_id=str(ev["ei"]),
            competition=competition,
            home=home,
            away=away,
            kickoff_utc=parse_kickoff(ev["ed"]),
        )
        for mk in (ev.get("mmkW") or {}).values():
            spec = MARKETS.get(mk.get("mn", ""))
            if spec is None:
                continue
            market, selections = spec
            for line_key, block in (mk.get("spd") or {}).items():
                line = float(line_key) if market is Market.OU else None
                for sel in block.get("asl") or []:
                    canon = selections.get(sel.get("sn", ""))
                    price = float(sel.get("ov") or 0)
                    if canon and price > 1.0:
                        out.odds.append(RawOdds(market, canon, price, line))
        return out
