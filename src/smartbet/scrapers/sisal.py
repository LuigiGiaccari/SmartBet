"""Sisal (sisal.it) - Italian book. Notes: docs/bookmakers/sisal.md.

The competition page loads ``schedaManifestazione`` from betting.sisal.it: the
events (``avvenimentoFeList``) and their markets (``infoAggiuntivaMap``).
Odds are integers x100 (``190`` = 1.90). Kickoffs are UTC.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, ClassVar

from smartbet.markets import Market
from smartbet.scrapers.base import RawEventOdds, RawOdds, Scraper, register
from smartbet.scrapers.browser import capture_json

BASE = "https://www.sisal.it/scommesse-matchpoint/quote/calcio"

# codiceScommessa -> (market, {esito description: canonical selection})
MARKETS: dict[int, tuple[Market, dict[str, str]]] = {
    3: (Market.M1X2, {"1": "1", "X": "X", "2": "2"}),
    7989: (Market.OU, {"UNDER": "UNDER", "OVER": "OVER"}),
    18: (Market.BTTS, {"GOAL": "YES", "NOGOAL": "NO"}),
}


def split_teams(name: str) -> tuple[str, str]:
    home, away = re.split(r"\s+-\s+", name.strip(), maxsplit=1)
    return home.strip(), away.strip()


@register
class SisalScraper(Scraper):
    name = "sisal"
    pages: ClassVar[list[tuple[str, str]]] = [
        ("Serie A", f"{BASE}/serie-a"),
        ("Premier League", f"{BASE}/inghilterra/premier-league"),
    ]
    api_pattern: ClassVar[str] = r"/palinsesto/prematch/v1/schedaManifestazione/"
    headless: ClassVar[bool] = False  # the site refuses headless browsers

    async def fetch(self) -> list[RawEventOdds]:
        return self.parse(await capture_json(self.pages, self.api_pattern, headless=self.headless))

    def parse(self, payload: list[dict[str, Any]]) -> list[RawEventOdds]:
        out: list[RawEventOdds] = []
        for page in payload:
            out += self._parse_page(page["competition"], page["response"])
        return out

    def _parse_page(self, competition: str, data: dict[str, Any]) -> list[RawEventOdds]:
        events: dict[str, RawEventOdds] = {}
        for ev in data.get("avvenimentoFeList") or []:
            if ev.get("stato") != 1 or ev.get("live"):
                continue
            key = f"{ev['codicePalinsesto']}-{ev['codiceAvvenimento']}"
            try:
                home, away = split_teams(ev["descrizione"])
            except ValueError:
                continue  # not "Home - Away" (e.g. outrights)
            events[key] = RawEventOdds(
                bookmaker=self.name,
                external_id=key,
                competition=competition,
                home=home,
                away=away,
                kickoff_utc=datetime.fromisoformat(ev["data"].replace("Z", "+00:00")),
            )
        for info in (data.get("infoAggiuntivaMap") or {}).values():
            ev_out = events.get(f"{info['codicePalinsesto']}-{info['codiceAvvenimento']}")
            spec = MARKETS.get(info.get("codiceScommessa"))
            if ev_out is None or spec is None or info.get("stato") != 1:
                continue
            market, selections = spec
            line = info["idInfoAggiuntiva"] / 100 if market is Market.OU else None
            for esito in info.get("esitoList") or []:
                sel = selections.get(str(esito.get("descrizione", "")).strip().upper())
                quota = esito.get("quota") or 0
                if sel and esito.get("stato") == 1 and quota > 100:
                    ev_out.odds.append(RawOdds(market, sel, quota / 100, line))
        return [e for e in events.values() if e.odds]
