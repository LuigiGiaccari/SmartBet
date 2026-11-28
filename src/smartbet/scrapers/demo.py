"""Synthetic bookmakers for developing and testing without network access.

They produce realistic-looking odds for a fixed list of fixtures:

* ``demo_sharp`` - low margin, little noise: plays the role of Pinnacle.
* ``demo_book_a`` / ``demo_book_b`` - Italian-style books: higher margin, more
  noise, and *different team-name spellings* so the matcher has work to do.

Prices change every 5 minutes (seeded by time bucket), so pressing Refresh
shows movement. Kickoffs are fixed per day, always 1-3 days ahead.
``demo_book_b`` also lists a match the sharp book doesn't have, which ends up
on the dashboard's *Unmatched* page. Never used for real decisions.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar

from smartbet.markets import parse_market_key
from smartbet.scrapers.base import RawEventOdds, RawOdds, Scraper, register

Fixture = tuple[str, str, str, int, tuple[float, float, float], float, float]

# competition, home, away, hours after today's midnight UTC, (p1, pX, p2), p_over_2.5, p_btts
FIXTURES: list[Fixture] = [
    ("Serie A", "Inter", "Milan", 43, (0.48, 0.26, 0.26), 0.55, 0.56),
    ("Serie A", "Juventus", "Napoli", 45, (0.40, 0.30, 0.30), 0.45, 0.50),
    ("Serie A", "Roma", "Lazio", 67, (0.38, 0.30, 0.32), 0.48, 0.52),
    ("Serie A", "Atalanta", "Fiorentina", 69, (0.55, 0.24, 0.21), 0.60, 0.58),
    ("Premier League", "Arsenal", "Chelsea", 44, (0.50, 0.25, 0.25), 0.58, 0.55),
    ("Premier League", "Manchester United", "Tottenham", 46, (0.42, 0.26, 0.32), 0.62, 0.60),
    ("Premier League", "Liverpool", "Manchester City", 68, (0.40, 0.25, 0.35), 0.65, 0.62),
]

# Matches listed by only one bookmaker.
EXTRA_FIXTURES: dict[str, list[Fixture]] = {
    "demo_book_b": [("Serie A", "Como", "Parma", 66, (0.45, 0.28, 0.27), 0.50, 0.50)],
}

ALIASES: dict[str, dict[str, str]] = {
    "demo_book_a": {
        "Inter": "FC Internazionale",
        "Milan": "AC Milan",
        "Manchester United": "Man Utd",
        "Manchester City": "Man City",
        "Napoli": "SSC Napoli",
    },
    "demo_book_b": {
        "Inter": "Internazionale",
        "Roma": "AS Roma",
        "Tottenham": "Tottenham Hotspur",
        "Liverpool": "Liverpool FC",
        "Fiorentina": "ACF Fiorentina",
    },
}


class _DemoScraper(Scraper):
    margin: ClassVar[float]
    noise: ClassVar[float]

    async def fetch(self) -> list[RawEventOdds]:
        return self.parse(self.generate_payload(datetime.now(UTC)))

    def generate_payload(self, now: datetime) -> dict[str, Any]:
        """Build a payload shaped like a typical bookmaker JSON API response."""
        bucket = int(now.timestamp() // 300)
        rng = random.Random(f"{self.name}:{bucket}")
        base = now.replace(hour=0, minute=0, second=0, microsecond=0)
        names = ALIASES.get(self.name, {})

        def prices(sels: tuple[str, ...], probs: tuple[float, ...]) -> dict[str, float]:
            # Noise goes into the probabilities, then the book's margin is applied
            # exactly, so no single book ever has a negative margin.
            noisy = [p * (1 + rng.gauss(0, self.noise)) for p in probs]
            total = sum(noisy)
            return {
                s: max(1.01, round(1 / (q / total * (1 + self.margin)), 2))
                for s, q in zip(sels, noisy, strict=True)
            }

        events = []
        fixtures = FIXTURES + EXTRA_FIXTURES.get(self.name, [])
        for i, (comp, home, away, hours, p1x2, p_over, p_btts) in enumerate(fixtures):
            events.append(
                {
                    "id": f"{self.name}-{i}",
                    "league": comp,
                    "home": names.get(home, home),
                    "away": names.get(away, away),
                    "start": (base + timedelta(hours=hours)).isoformat(),
                    "markets": {
                        "1X2": prices(("1", "X", "2"), p1x2),
                        "OU_2.5": prices(("UNDER", "OVER"), (1 - p_over, p_over)),
                        "BTTS": prices(("YES", "NO"), (p_btts, 1 - p_btts)),
                    },
                }
            )
        return {"events": events}

    def parse(self, payload: dict[str, Any]) -> list[RawEventOdds]:
        out = []
        for ev in payload["events"]:
            odds = []
            for key, sels in ev["markets"].items():
                market, line = parse_market_key(key)
                odds += [RawOdds(market, sel, float(p), line) for sel, p in sels.items()]
            out.append(
                RawEventOdds(
                    bookmaker=self.name,
                    external_id=ev["id"],
                    competition=ev["league"],
                    home=ev["home"],
                    away=ev["away"],
                    kickoff_utc=datetime.fromisoformat(ev["start"]),
                    odds=odds,
                )
            )
        return out


@register
class DemoSharp(_DemoScraper):
    name = "demo_sharp"
    is_reference = True
    margin = 0.025
    noise = 0.005


@register
class DemoBookA(_DemoScraper):
    name = "demo_book_a"
    margin = 0.06
    noise = 0.05


@register
class DemoBookB(_DemoScraper):
    name = "demo_book_b"
    margin = 0.07
    noise = 0.06
