"""Parsers of the real scrapers, run on responses saved during recon (Nov 2026)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from smartbet.markets import COMPLETE_MARKETS, Market
from smartbet.scrapers import get_scraper
from smartbet.scrapers.betfair import ou_line
from smartbet.scrapers.goldbet import parse_kickoff
from smartbet.scrapers.sisal import split_teams

FIXTURES = Path(__file__).parent / "fixtures"


def load(book: str, *names: str) -> list[dict]:
    """A fixture file holds one captured view, or a list of views (Betfair)."""
    views: list[dict] = []
    for n in names:
        data = json.loads((FIXTURES / book / f"{n}.json").read_text("utf-8"))
        views += data if isinstance(data, list) else [data]
    return views


def odds_of(event, market: Market, line: float | None = None) -> dict[str, float]:
    return {o.selection: o.price for o in event.odds if o.market is market and o.line == line}


def find(events, home: str, away: str):
    return next(e for e in events if e.home == home and e.away == away)


def test_sisal_parse():
    events = get_scraper("sisal")().parse(load("sisal", "serie_a"))
    assert len(events) == 13
    assert {e.competition for e in events} == {"Serie A"}
    ev = find(events, "Milan", "Parma")
    assert ev.external_id == "36491-1882"
    assert ev.kickoff_utc == datetime(2026, 12, 6, 19, 45, tzinfo=UTC)
    assert odds_of(ev, Market.M1X2) == {"1": 1.22, "X": 6.5, "2": 11.0}
    assert odds_of(ev, Market.OU, 2.5) == {"UNDER": 2.4, "OVER": 1.5}
    assert odds_of(ev, Market.BTTS) == {"YES": 2.4, "NO": 1.5}
    # double spaces in the site's names are cleaned up
    assert find(events, "Lazio", "Atalanta")


def test_sisal_split_teams():
    assert split_teams("Lazio  - Atalanta") == ("Lazio", "Atalanta")
    with pytest.raises(ValueError):
        split_teams("Vincente Serie A")


def test_goldbet_parse():
    events = get_scraper("goldbet")().parse(load("goldbet", "serie_a", "premier_league"))
    assert {e.competition for e in events} == {"Serie A", "Premier League"}
    ev = find(events, "Como", "Juventus")
    assert ev.kickoff_utc == datetime(2026, 11, 29, 19, 45, tzinfo=UTC)
    assert odds_of(ev, Market.M1X2) == {"1": 1.92, "X": 3.45, "2": 4.0}
    assert odds_of(ev, Market.OU, 2.5) == {"UNDER": 1.9, "OVER": 1.8}
    assert odds_of(ev, Market.BTTS) == {"YES": 1.63, "NO": 2.15}


def test_goldbet_kickoff_is_italian_time():
    assert parse_kickoff("29-11-2026 20:45") == datetime(2026, 11, 29, 19, 45, tzinfo=UTC)
    assert parse_kickoff("01-07-2026 20:45") == datetime(2026, 7, 1, 18, 45, tzinfo=UTC)  # DST


def test_betfair_parse_is_reference():
    cls = get_scraper("betfair")
    assert cls.is_reference
    events = cls().parse(load("betfair", "serie_a", "premier_league"))
    assert len(events) >= 15
    ev = find(events, "Como", "Juventus")
    assert ev.kickoff_utc == datetime(2026, 11, 29, 19, 45, tzinfo=UTC)
    # 1X2 from the default view, O/U from the dropdown views, merged per event
    assert odds_of(ev, Market.M1X2) == {"1": 1.96, "X": 3.6, "2": 4.6}
    assert odds_of(ev, Market.OU, 1.5) == {"UNDER": 4.1, "OVER": 1.3}
    assert odds_of(ev, Market.OU, 2.5) == {"UNDER": 2.02, "OVER": 1.97}
    assert odds_of(ev, Market.OU, 3.5) == {"UNDER": 1.41, "OVER": 3.4}
    # exchange back prices: overround close to zero, every event has every market
    for e in events:
        for market, line in [(Market.M1X2, None), *((Market.OU, x) for x in (1.5, 2.5, 3.5))]:
            prices = odds_of(e, market, line)
            assert prices, (e.home, e.away, market, line)
            total = sum(1 / p for p in prices.values())
            assert 0.97 < total < 1.08, (e.home, e.away, market, line, total)


def test_betfair_ou_line():
    assert ou_line("OVER_UNDER_25") == 2.5
    assert ou_line("OVER_UNDER_15") == 1.5
    assert ou_line("MATCH_ODDS") is None


@pytest.mark.parametrize(
    ("book", "files"),
    [
        ("sisal", ["serie_a", "premier_league"]),
        ("goldbet", ["serie_a", "premier_league"]),
        ("betfair", ["serie_a", "premier_league"]),
    ],
)
def test_complete_markets_have_all_selections(book, files):
    from smartbet.markets import SELECTIONS

    for ev in get_scraper(book)().parse(load(book, *files)):
        keys = {(o.market, o.line) for o in ev.odds}
        for market, line in keys:
            sels = set(odds_of(ev, market, line))
            if market in COMPLETE_MARKETS and len(sels) == len(SELECTIONS[market]):
                margin = sum(1 / p for p in odds_of(ev, market, line).values()) - 1
                assert -0.05 < margin < 0.20, (book, ev.home, market, line, margin)
