import json
from datetime import UTC, datetime, timedelta

import pytest

from smartbet import db
from smartbet.config import Settings
from smartbet.markets import Market
from smartbet.matching.matcher import match_all
from smartbet.opportunities import detect
from smartbet.scrapers import RawEventOdds, RawOdds

NOW = datetime(2030, 5, 10, 12, 0, tzinfo=UTC)
KICK = NOW + timedelta(hours=6)
SETTINGS = Settings(min_ev=0.02, bankroll=1000, kelly_fraction=0.25, max_stake_pct=0.02)


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    return c


def scrape(conn, book, prices, ref=False, at=NOW, kickoff=KICK):
    bid = db.get_or_create_bookmaker(conn, book, ref)
    odds = [RawOdds(Market.M1X2, s, p) for s, p in prices.items()]
    ev = RawEventOdds(book, "e1", "Serie A", "Inter", "Milan", kickoff, odds)
    db.save_scrape(conn, bid, [ev], at.isoformat(timespec="seconds"))


def open_opps(conn):
    return {
        r["opp_key"]: r for r in conn.execute("SELECT * FROM opportunity WHERE status = 'open'")
    }


def test_value_bet_and_surebet_detected(conn):
    scrape(conn, "sharp", {"1": 2.0, "X": 4.0, "2": 4.0}, ref=True)  # fair: 50/25/25
    scrape(conn, "book_a", {"1": 2.2, "X": 3.5, "2": 3.6})  # 1 has +10% EV
    scrape(conn, "book_b", {"1": 1.9, "X": 4.4, "2": 4.5})  # X +10%, 2 +12.5%
    match_all(conn)
    stats = detect(conn, SETTINGS, NOW)
    assert stats.value == 3 and stats.surebet == 1
    opps = open_opps(conn)

    v = opps["value:1:1X2:1:book_a"]
    d = json.loads(v["details_json"])
    assert v["edge"] == pytest.approx(0.10)
    assert d["fair_price"] == pytest.approx(2.0)
    assert d["stake"] == 20.0  # quarter Kelly 2.08% capped at 2%

    sb = opps["surebet:1:1X2"]
    legs = json.loads(sb["details_json"])["legs"]
    assert legs["1"]["bookmaker"] == "book_a" and legs["2"]["bookmaker"] == "book_b"
    assert sb["edge"] == pytest.approx(1 / (1 / 2.2 + 1 / 4.4 + 1 / 4.5) - 1)


def test_opportunity_lifecycle(conn):
    scrape(conn, "sharp", {"1": 2.0, "X": 4.0, "2": 4.0}, ref=True)
    scrape(conn, "book_a", {"1": 2.2, "X": 3.5, "2": 3.6})
    match_all(conn)
    detect(conn, SETTINGS, NOW)

    later = NOW + timedelta(minutes=3)
    scrape(conn, "sharp", {"1": 2.0, "X": 4.0, "2": 4.0}, ref=True, at=later)
    scrape(conn, "book_a", {"1": 2.3, "X": 3.5, "2": 3.6}, at=later)  # edge grows
    detect(conn, SETTINGS, later)
    # at 2.30 it is also a surebet with the sharp book's X and 2
    assert set(open_opps(conn)) == {"value:1:1X2:1:book_a", "surebet:1:1X2"}
    v = open_opps(conn)["value:1:1X2:1:book_a"]
    assert v["detected_at"] == NOW.isoformat(timespec="seconds")
    assert v["max_edge"] == pytest.approx(0.15)

    gone_at = later + timedelta(minutes=3)
    scrape(conn, "sharp", {"1": 2.0, "X": 4.0, "2": 4.0}, ref=True, at=gone_at)
    scrape(conn, "book_a", {"1": 1.95, "X": 3.5, "2": 3.6}, at=gone_at)  # price cut
    stats = detect(conn, SETTINGS, gone_at)
    assert stats.gone == 2 and not open_opps(conn)
    row = conn.execute("SELECT status, last_seen FROM opportunity WHERE type = 'value'").fetchone()
    assert row["status"] == "gone" and row["last_seen"] == later.isoformat(timespec="seconds")


def test_stale_odds_and_past_events_ignored(conn):
    old = NOW - timedelta(minutes=30)
    scrape(conn, "sharp", {"1": 2.0, "X": 4.0, "2": 4.0}, ref=True)
    scrape(conn, "book_a", {"1": 2.5, "X": 3.5, "2": 3.6}, at=old)  # stale
    match_all(conn)
    assert detect(conn, SETTINGS, NOW).value == 0
    # same odds, fresh, but the match already started
    assert detect(conn, SETTINGS, KICK + timedelta(minutes=1)).value == 0


def test_unmatched_listings_are_ignored(conn):
    scrape(conn, "sharp", {"1": 2.0, "X": 4.0, "2": 4.0}, ref=True)
    match_all(conn)
    bid = db.get_or_create_bookmaker(conn, "book_a")
    ev = RawEventOdds("book_a", "x", "Serie A", "Como", "Parma", KICK,
                      [RawOdds(Market.M1X2, "1", 9.0)])  # fmt: skip
    db.save_scrape(conn, bid, [ev], NOW.isoformat(timespec="seconds"))
    match_all(conn)
    assert detect(conn, SETTINGS, NOW).value == 0
