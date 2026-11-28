import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from smartbet import db
from smartbet.markets import Market
from smartbet.matching.matcher import (
    link_manually,
    match_all,
    name_similarity,
    suggest_events,
    unlink,
)
from smartbet.matching.normalize import normalize_team_name as norm
from smartbet.pipeline import run_scrapers
from smartbet.scrapers import RawEventOdds, RawOdds

KICK = datetime(2030, 5, 10, 18, 45, tzinfo=UTC)


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    return c


def add(conn, book, ext, home, away, kickoff=KICK, ref=False):
    bid = db.get_or_create_bookmaker(conn, book, ref)
    ev = RawEventOdds(book, ext, "Serie A", home, away, kickoff, [RawOdds(Market.M1X2, "1", 2.0)])
    db.save_scrape(conn, bid, [ev])
    return conn.execute(
        "SELECT id FROM raw_event WHERE bookmaker_id=? AND external_id=?", (bid, ext)
    ).fetchone()["id"]


def event_of(conn, raw_id):
    return conn.execute("SELECT event_id FROM raw_event WHERE id=?", (raw_id,)).fetchone()[0]


@pytest.mark.parametrize(
    ("a", "b", "low"),
    [
        ("Inter", "FC Internazionale", 90),
        ("Manchester United", "Man Utd", 100),
        ("Roma", "AS Roma", 100),
        ("Hellas Verona", "Verona", 90),
        ("Inter Milano", "Internazionale Milano", 90),
    ],
)
def test_similar_names(a, b, low):
    assert name_similarity(norm(a), norm(b)) >= low


def test_different_teams_score_low():
    assert name_similarity(norm("Inter"), norm("Juventus")) < 60
    for a, b in [
        ("Manchester City", "Manchester United"),
        ("Real Madrid", "Atletico Madrid"),
        ("Man City", "Man Utd"),
    ]:
        assert name_similarity(norm(a), norm(b)) < 60, (a, b)


def test_demo_books_fully_matched(conn):
    names = ["demo_sharp", "demo_book_a", "demo_book_b"]
    asyncio.run(run_scrapers(conn, names))
    stats = match_all(conn)
    # 7 reference events; 7 + 7 book listings linked; Como-Parma only on book_b
    assert (stats.created, stats.matched, stats.unmatched) == (7, 14, 1)
    assert conn.execute("SELECT COUNT(*) FROM event").fetchone()[0] == 7
    # every event has exactly one listing per bookmaker
    per_event = conn.execute(
        "SELECT COUNT(*) n FROM raw_event WHERE event_id IS NOT NULL GROUP BY event_id"
    ).fetchall()
    assert {r["n"] for r in per_event} == {3}
    # aliases learned -> second pass has nothing to do
    assert (match_all(conn).matched, match_all(conn).unmatched) == (0, 1)


def test_kickoff_window(conn):
    add(conn, "ref", "r1", "Inter", "Milan", ref=True)
    near = add(conn, "b", "b1", "FC Internazionale", "AC Milan", KICK + timedelta(minutes=10))
    far = add(conn, "c", "c1", "Inter", "Milan", KICK + timedelta(hours=2))
    stats = match_all(conn)
    assert stats.matched == 1 and stats.unmatched == 1
    assert event_of(conn, near) is not None
    assert event_of(conn, far) is None


def test_wrong_teams_not_matched(conn):
    add(conn, "ref", "r1", "Inter", "Milan", ref=True)
    raw = add(conn, "b", "b1", "Juventus", "Milan")
    match_all(conn)
    assert event_of(conn, raw) is None


def test_ambiguous_left_for_human(conn):
    add(conn, "ref", "r1", "Manchester United", "Everton", ref=True)
    add(conn, "ref", "r2", "Manchester City", "Everton U21", ref=True)
    raw = add(conn, "b", "b1", "Manchester", "Everton")
    match_all(conn)
    assert event_of(conn, raw) is None


def test_one_listing_per_bookmaker_per_event(conn):
    add(conn, "ref", "r1", "Inter", "Milan", ref=True)
    first = add(conn, "b", "b1", "Inter", "Milan")
    dup = add(conn, "b", "b2", "Internazionale", "Milan")
    match_all(conn)
    assert event_of(conn, first) is not None
    assert event_of(conn, dup) is None


def test_manual_link_teaches_aliases(conn):
    add(conn, "ref", "r1", "Inter", "Milan", ref=True)
    raw = add(conn, "b", "b1", "Beneamata", "Diavolo")  # nicknames: no automatic match
    match_all(conn)
    assert event_of(conn, raw) is None
    # another match two hours later must not be suggested first
    add(conn, "ref", "r9", "Juventus", "Napoli", KICK + timedelta(hours=2), ref=True)
    match_all(conn)
    cand, other = suggest_events(conn, raw)
    assert cand.minutes_off == 0 and other.minutes_off == 120
    link_manually(conn, raw, cand.event_id)
    assert event_of(conn, raw) == cand.event_id

    # next week, same spelling on the same book -> automatic
    later = KICK + timedelta(days=7)
    add(conn, "ref", "r2", "Inter", "Milan", later, ref=True)
    raw2 = add(conn, "b", "b2", "Beneamata", "Diavolo", later)
    match_all(conn)
    assert event_of(conn, raw2) is not None

    unlink(conn, raw)
    assert event_of(conn, raw) is None


def test_event_kickoff_follows_reference(conn):
    add(conn, "ref", "r1", "Inter", "Milan", ref=True)
    match_all(conn)
    add(conn, "ref", "r1", "Inter", "Milan", KICK + timedelta(days=1), ref=True)  # postponed
    match_all(conn)
    (kickoff,) = conn.execute("SELECT kickoff_utc FROM event").fetchone()
    assert kickoff == (KICK + timedelta(days=1)).isoformat(timespec="seconds")
