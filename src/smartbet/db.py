"""SQLite storage. Plain sqlite3, no ORM: the schema is small and explicit."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

from smartbet.markets import market_key
from smartbet.scrapers.base import RawEventOdds

SCHEMA = """
CREATE TABLE IF NOT EXISTS bookmaker (
    id           INTEGER PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE,
    is_reference INTEGER NOT NULL DEFAULT 0,
    enabled      INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS competition (
    id             INTEGER PRIMARY KEY,
    canonical_name TEXT NOT NULL UNIQUE,
    country        TEXT
);

CREATE TABLE IF NOT EXISTS team (
    id             INTEGER PRIMARY KEY,
    canonical_name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS team_alias (
    id           INTEGER PRIMARY KEY,
    team_id      INTEGER NOT NULL REFERENCES team(id) ON DELETE CASCADE,
    bookmaker_id INTEGER REFERENCES bookmaker(id) ON DELETE CASCADE,
    alias        TEXT NOT NULL,           -- normalized name
    UNIQUE (bookmaker_id, alias)
);

CREATE TABLE IF NOT EXISTS event (
    id             INTEGER PRIMARY KEY,
    competition_id INTEGER REFERENCES competition(id),
    home_team_id   INTEGER NOT NULL REFERENCES team(id),
    away_team_id   INTEGER NOT NULL REFERENCES team(id),
    kickoff_utc    TEXT NOT NULL,
    UNIQUE (home_team_id, away_team_id, kickoff_utc)
);

CREATE TABLE IF NOT EXISTS raw_event (
    id              INTEGER PRIMARY KEY,
    bookmaker_id    INTEGER NOT NULL REFERENCES bookmaker(id) ON DELETE CASCADE,
    external_id     TEXT NOT NULL,
    competition_raw TEXT,
    home_raw        TEXT NOT NULL,
    away_raw        TEXT NOT NULL,
    kickoff_utc     TEXT NOT NULL,
    event_id        INTEGER REFERENCES event(id) ON DELETE SET NULL,
    first_seen      TEXT NOT NULL,
    last_seen       TEXT NOT NULL,
    UNIQUE (bookmaker_id, external_id)
);

-- Latest price per (raw event, market, selection).
CREATE TABLE IF NOT EXISTS odds (
    id           INTEGER PRIMARY KEY,
    raw_event_id INTEGER NOT NULL REFERENCES raw_event(id) ON DELETE CASCADE,
    market       TEXT NOT NULL,           -- market key, e.g. "1X2", "OU_2.5"
    line         REAL,
    selection    TEXT NOT NULL,
    price        REAL NOT NULL,
    scraped_at   TEXT NOT NULL,
    UNIQUE (raw_event_id, market, selection)
);

-- Append-only: one row each time a price changes (line movement, CLV).
CREATE TABLE IF NOT EXISTS odds_history (
    id           INTEGER PRIMARY KEY,
    raw_event_id INTEGER NOT NULL REFERENCES raw_event(id) ON DELETE CASCADE,
    market       TEXT NOT NULL,
    line         REAL,
    selection    TEXT NOT NULL,
    price        REAL NOT NULL,
    scraped_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS opportunity (
    id           INTEGER PRIMARY KEY,
    type         TEXT NOT NULL CHECK (type IN ('value', 'surebet')),
    event_id     INTEGER NOT NULL REFERENCES event(id) ON DELETE CASCADE,
    market       TEXT NOT NULL,
    details_json TEXT NOT NULL,
    edge_pct     REAL NOT NULL,
    detected_at  TEXT NOT NULL,
    last_seen    TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'gone'))
);

CREATE TABLE IF NOT EXISTS scraper_run (
    id           INTEGER PRIMARY KEY,
    bookmaker_id INTEGER NOT NULL REFERENCES bookmaker(id) ON DELETE CASCADE,
    started_at   TEXT NOT NULL,
    finished_at  TEXT,
    ok           INTEGER,
    n_events     INTEGER,
    n_odds       INTEGER,
    error        TEXT
);

CREATE INDEX IF NOT EXISTS ix_raw_event_event ON raw_event(event_id);
CREATE INDEX IF NOT EXISTS ix_history_lookup ON odds_history(raw_event_id, market, selection);
CREATE INDEX IF NOT EXISTS ix_run_bookmaker ON scraper_run(bookmaker_id, started_at);
"""


def utcnow() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def connect(path: str | Path) -> sqlite3.Connection:
    """Open (and create if needed) the database. Use ':memory:' in tests."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if str(path) != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def get_or_create_bookmaker(conn: sqlite3.Connection, name: str, is_reference: bool = False) -> int:
    conn.execute(
        "INSERT INTO bookmaker(name, is_reference) VALUES (?, ?) "
        "ON CONFLICT(name) DO UPDATE SET is_reference = excluded.is_reference",
        (name, int(is_reference)),
    )
    row = conn.execute("SELECT id FROM bookmaker WHERE name = ?", (name,)).fetchone()
    conn.commit()
    return int(row["id"])


def save_scrape(
    conn: sqlite3.Connection,
    bookmaker_id: int,
    events: Iterable[RawEventOdds],
    scraped_at: str | None = None,
) -> tuple[int, int]:
    """Upsert raw events and their latest odds. Returns (n_events, n_odds)."""
    ts = scraped_at or utcnow()
    n_events = n_odds = 0
    with conn:
        for ev in events:
            conn.execute(
                """
                INSERT INTO raw_event(bookmaker_id, external_id, competition_raw,
                                      home_raw, away_raw, kickoff_utc, first_seen, last_seen)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(bookmaker_id, external_id) DO UPDATE SET
                    competition_raw = excluded.competition_raw,
                    home_raw        = excluded.home_raw,
                    away_raw        = excluded.away_raw,
                    kickoff_utc     = excluded.kickoff_utc,
                    last_seen       = excluded.last_seen
                """,
                (
                    bookmaker_id,
                    ev.external_id,
                    ev.competition,
                    ev.home,
                    ev.away,
                    ev.kickoff_utc.astimezone(UTC).isoformat(timespec="seconds"),
                    ts,
                    ts,
                ),
            )
            raw_id = conn.execute(
                "SELECT id FROM raw_event WHERE bookmaker_id = ? AND external_id = ?",
                (bookmaker_id, ev.external_id),
            ).fetchone()["id"]
            n_events += 1

            for o in ev.odds:
                key = market_key(o.market, o.line)
                prev = conn.execute(
                    "SELECT price FROM odds WHERE raw_event_id = ? AND market = ? "
                    "AND selection = ?",
                    (raw_id, key, o.selection),
                ).fetchone()
                conn.execute(
                    """
                    INSERT INTO odds(raw_event_id, market, line, selection, price, scraped_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(raw_event_id, market, selection) DO UPDATE SET
                        price = excluded.price, scraped_at = excluded.scraped_at
                    """,
                    (raw_id, key, o.line, o.selection, o.price, ts),
                )
                if prev is None or prev["price"] != o.price:
                    conn.execute(
                        "INSERT INTO odds_history(raw_event_id, market, line, selection, "
                        "price, scraped_at) VALUES (?, ?, ?, ?, ?, ?)",
                        (raw_id, key, o.line, o.selection, o.price, ts),
                    )
                n_odds += 1
    return n_events, n_odds


def start_run(conn: sqlite3.Connection, bookmaker_id: int) -> int:
    cur = conn.execute(
        "INSERT INTO scraper_run(bookmaker_id, started_at) VALUES (?, ?)",
        (bookmaker_id, utcnow()),
    )
    conn.commit()
    return int(cur.lastrowid)


def finish_run(
    conn: sqlite3.Connection,
    run_id: int,
    ok: bool,
    n_events: int = 0,
    n_odds: int = 0,
    error: str | None = None,
) -> None:
    conn.execute(
        "UPDATE scraper_run SET finished_at = ?, ok = ?, n_events = ?, n_odds = ?, error = ? "
        "WHERE id = ?",
        (utcnow(), int(ok), n_events, n_odds, error, run_id),
    )
    conn.commit()


def latest_odds(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT b.name AS bookmaker, b.is_reference, r.competition_raw AS competition,
               r.home_raw AS home, r.away_raw AS away, r.kickoff_utc AS kickoff,
               o.market, o.selection, o.price, o.scraped_at
        FROM odds o
        JOIN raw_event r ON r.id = o.raw_event_id
        JOIN bookmaker b ON b.id = r.bookmaker_id
        ORDER BY r.kickoff_utc, r.home_raw, b.name, o.market, o.selection
        """
    ).fetchall()


def recent_runs(conn: sqlite3.Connection, limit: int = 50) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT b.name AS bookmaker, s.started_at, s.finished_at, s.ok,
               s.n_events, s.n_odds, s.error
        FROM scraper_run s JOIN bookmaker b ON b.id = s.bookmaker_id
        ORDER BY s.id DESC LIMIT ?
        """,
        (limit,),
    ).fetchall()
