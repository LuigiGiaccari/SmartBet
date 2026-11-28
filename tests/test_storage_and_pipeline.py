import asyncio
from datetime import UTC, datetime

import pytest

from smartbet import db
from smartbet.markets import Market
from smartbet.pipeline import run_scrapers
from smartbet.scrapers import RawEventOdds, RawOdds, available_scrapers, get_scraper


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    return c


def _event(price: float) -> RawEventOdds:
    return RawEventOdds(
        bookmaker="t",
        external_id="e1",
        competition="Serie A",
        home="Inter",
        away="Milan",
        kickoff_utc=datetime(2026, 12, 1, 19, 45, tzinfo=UTC),
        odds=[RawOdds(Market.M1X2, "1", price), RawOdds(Market.OU, "OVER", 1.9, 2.5)],
    )


def test_save_scrape_upserts_and_tracks_history(conn):
    bid = db.get_or_create_bookmaker(conn, "t")
    assert db.save_scrape(conn, bid, [_event(2.0)]) == (1, 2)
    db.save_scrape(conn, bid, [_event(2.0)])  # same prices: no new history
    db.save_scrape(conn, bid, [_event(2.1)])  # price moved
    assert conn.execute("SELECT COUNT(*) FROM raw_event").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM odds").fetchone()[0] == 2
    assert conn.execute("SELECT COUNT(*) FROM odds_history").fetchone()[0] == 3
    row = conn.execute("SELECT price FROM odds WHERE market='1X2'").fetchone()
    assert row["price"] == 2.1
    keys = {r["market"] for r in db.latest_odds(conn)}
    assert keys == {"1X2", "OU_2.5"}


def test_raw_odds_validation():
    with pytest.raises(ValueError):
        RawOdds(Market.M1X2, "OVER", 2.0)
    with pytest.raises(ValueError):
        RawOdds(Market.OU, "OVER", 2.0)  # missing line
    with pytest.raises(ValueError):
        RawOdds(Market.BTTS, "YES", 1.0)


def test_demo_payload_parse_is_deterministic():
    scraper = get_scraper("demo_book_a")()
    now = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    payload = scraper.generate_payload(now)
    events = scraper.parse(payload)
    assert events == scraper.parse(scraper.generate_payload(now))
    assert len(events) == 7
    assert any(e.home == "FC Internazionale" for e in events)
    assert all(len(e.odds) == 7 for e in events)


def test_pipeline_runs_all_demo_scrapers(conn):
    names = [n for n in available_scrapers() if n.startswith("demo")]
    results = asyncio.run(run_scrapers(conn, names))
    assert all(r.ok for r in results), results
    runs = db.recent_runs(conn)
    assert len(runs) == len(names) and all(r["ok"] == 1 for r in runs)
    ref = conn.execute("SELECT name FROM bookmaker WHERE is_reference = 1").fetchall()
    assert [r["name"] for r in ref] == ["demo_sharp"]


def test_pipeline_records_failures(conn, monkeypatch):
    cls = get_scraper("demo_book_b")

    async def boom(self):
        raise RuntimeError("site changed")

    monkeypatch.setattr(cls, "fetch", boom)
    (result,) = asyncio.run(run_scrapers(conn, ["demo_book_b"]))
    assert not result.ok and "site changed" in result.error
    assert db.recent_runs(conn)[0]["ok"] == 0
