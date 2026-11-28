"""Link raw events (one per bookmaker) to canonical events.

How it works:

1. Reference (sharp) bookmakers define the canonical events and team names.
   Their raw events are matched to an existing event if possible, otherwise a
   new event is created.
2. Other bookmakers' raw events are matched against canonical events whose
   kickoff is within +/-15 minutes. Each team name gets a 0-100 similarity
   score; an event is accepted if both teams score well and it clearly beats
   the runner-up.
3. Every successful match teaches the bookmaker's spelling as an alias, so the
   next refresh is an exact lookup.
4. Anything not matched stays ``event_id = NULL`` and shows up on the
   dashboard's *Unmatched* page for a one-click manual link.
"""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from rapidfuzz import fuzz

from smartbet.matching.normalize import normalize_team_name

KICKOFF_WINDOW = timedelta(minutes=15)
MIN_TEAM_SCORE = 60  # each team must at least look similar
MIN_EVENT_SCORE = 80  # average of home and away
MIN_MARGIN = 5  # best candidate must beat the second by this much


def name_similarity(a: str, b: str) -> float:
    """Similarity (0-100) of two *normalized* team names."""
    if a == b:
        return 100.0
    score = fuzz.token_set_ratio(a, b)
    # Shared word but different distinguishing words: "manchester city" vs
    # "manchester united", "real madrid" vs "atletico madrid". Different teams.
    ta, tb = set(a.split()), set(b.split())
    only_a, only_b = ta - tb, tb - ta
    distinct = fuzz.ratio(" ".join(sorted(only_a)), " ".join(sorted(only_b))) < 60
    if ta & tb and only_a and only_b and distinct:
        score = min(score, 50.0)
    # Abbreviation of the first word: "inter" vs "internazionale milano".
    fa, fb = a.split()[0], b.split()[0]
    short, long_ = sorted((fa, fb), key=len)
    if len(short) >= 4 and short != long_ and long_.startswith(short):
        score = max(score, 90.0)
    return float(score)


@dataclass
class MatchStats:
    created: int = 0
    matched: int = 0
    unmatched: int = 0


@dataclass(frozen=True)
class Candidate:
    event_id: int
    score: float
    home_score: float
    away_score: float
    minutes_off: float = 0.0  # |kickoff difference|


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


class Matcher:
    def __init__(self, conn: sqlite3.Connection, window: timedelta = KICKOFF_WINDOW) -> None:
        self.conn = conn
        self.window = window
        # team_id -> every normalized name we know for it
        self.names: dict[int, set[str]] = defaultdict(set)
        # normalized alias -> team_id
        self.alias: dict[str, int] = {}
        for r in conn.execute("SELECT id, canonical_name FROM team"):
            self.names[r["id"]].add(normalize_team_name(r["canonical_name"]))
        for r in conn.execute("SELECT team_id, alias FROM team_alias"):
            self.names[r["team_id"]].add(r["alias"])
            self.alias.setdefault(r["alias"], r["team_id"])

    # ------------------------------------------------------------- scoring
    def team_score(self, raw_name: str, team_id: int) -> float:
        norm = normalize_team_name(raw_name)
        if self.alias.get(norm) == team_id:
            return 100.0
        return max((name_similarity(norm, n) for n in self.names[team_id]), default=0.0)

    def candidates(self, raw: sqlite3.Row, window: timedelta | None = None) -> list[Candidate]:
        """Canonical events near the raw event's kickoff, best first."""
        kickoff = datetime.fromisoformat(raw["kickoff_utc"])
        w = window or self.window
        rows = self.conn.execute(
            """
            SELECT e.id, e.home_team_id, e.away_team_id, e.kickoff_utc FROM event e
            WHERE e.kickoff_utc BETWEEN ? AND ?
              AND NOT EXISTS (SELECT 1 FROM raw_event r
                              WHERE r.event_id = e.id AND r.bookmaker_id = ? AND r.id != ?)
            """,
            (_iso(kickoff - w), _iso(kickoff + w), raw["bookmaker_id"], raw["id"]),
        ).fetchall()
        out = []
        for e in rows:
            hs = self.team_score(raw["home_raw"], e["home_team_id"])
            as_ = self.team_score(raw["away_raw"], e["away_team_id"])
            off = abs((datetime.fromisoformat(e["kickoff_utc"]) - kickoff).total_seconds()) / 60
            out.append(Candidate(e["id"], (hs + as_) / 2, hs, as_, off))
        return sorted(out, key=lambda c: c.score, reverse=True)

    def find_event(self, raw: sqlite3.Row) -> int | None:
        cands = [
            c for c in self.candidates(raw) if min(c.home_score, c.away_score) >= MIN_TEAM_SCORE
        ]
        if not cands or cands[0].score < MIN_EVENT_SCORE:
            return None
        if len(cands) > 1 and cands[0].score - cands[1].score < MIN_MARGIN:
            return None  # ambiguous: let a human decide
        return cands[0].event_id

    # ------------------------------------------------------------- writing
    def _learn_alias(self, team_id: int, bookmaker_id: int, raw_name: str) -> None:
        norm = normalize_team_name(raw_name)
        self.conn.execute(
            "INSERT OR IGNORE INTO team_alias(team_id, bookmaker_id, alias) VALUES (?, ?, ?)",
            (team_id, bookmaker_id, norm),
        )
        self.names[team_id].add(norm)
        self.alias.setdefault(norm, team_id)

    def link(self, raw: sqlite3.Row, event_id: int) -> None:
        e = self.conn.execute(
            "SELECT home_team_id, away_team_id FROM event WHERE id = ?", (event_id,)
        ).fetchone()
        self.conn.execute("UPDATE raw_event SET event_id = ? WHERE id = ?", (event_id, raw["id"]))
        self._learn_alias(e["home_team_id"], raw["bookmaker_id"], raw["home_raw"])
        self._learn_alias(e["away_team_id"], raw["bookmaker_id"], raw["away_raw"])

    def _team_for(self, raw_name: str) -> int:
        norm = normalize_team_name(raw_name)
        if norm in self.alias:
            return self.alias[norm]
        self.conn.execute("INSERT OR IGNORE INTO team(canonical_name) VALUES (?)", (raw_name,))
        team_id = self.conn.execute(
            "SELECT id FROM team WHERE canonical_name = ?", (raw_name,)
        ).fetchone()["id"]
        self.names[team_id].add(norm)
        return int(team_id)

    def create_event(self, raw: sqlite3.Row) -> int:
        comp = raw["competition_raw"] or "Unknown"
        self.conn.execute("INSERT OR IGNORE INTO competition(canonical_name) VALUES (?)", (comp,))
        comp_id = self.conn.execute(
            "SELECT id FROM competition WHERE canonical_name = ?", (comp,)
        ).fetchone()["id"]
        home, away = self._team_for(raw["home_raw"]), self._team_for(raw["away_raw"])
        self.conn.execute(
            "INSERT OR IGNORE INTO event(competition_id, home_team_id, away_team_id, kickoff_utc) "
            "VALUES (?, ?, ?, ?)",
            (comp_id, home, away, raw["kickoff_utc"]),
        )
        event_id = self.conn.execute(
            "SELECT id FROM event WHERE home_team_id = ? AND away_team_id = ? AND kickoff_utc = ?",
            (home, away, raw["kickoff_utc"]),
        ).fetchone()["id"]
        self.link(raw, event_id)
        return int(event_id)


_RAW_SELECT = """
    SELECT r.id, r.bookmaker_id, r.competition_raw, r.home_raw, r.away_raw, r.kickoff_utc,
           b.is_reference
    FROM raw_event r JOIN bookmaker b ON b.id = r.bookmaker_id
"""


def match_all(conn: sqlite3.Connection, window: timedelta = KICKOFF_WINDOW) -> MatchStats:
    """Match every unlinked raw event. Safe to run after every scrape."""
    m = Matcher(conn, window)
    stats = MatchStats()
    rows = conn.execute(
        _RAW_SELECT + " WHERE r.event_id IS NULL ORDER BY b.is_reference DESC, r.kickoff_utc"
    ).fetchall()
    with conn:
        for raw in rows:
            event_id = m.find_event(raw)
            if event_id is not None:
                m.link(raw, event_id)
                stats.matched += 1
            elif raw["is_reference"]:
                m.create_event(raw)
                stats.created += 1
            else:
                stats.unmatched += 1
        # Kickoff times move (postponements): follow the reference bookmaker.
        conn.execute(
            """
            UPDATE event SET kickoff_utc = (
                SELECT r.kickoff_utc FROM raw_event r JOIN bookmaker b ON b.id = r.bookmaker_id
                WHERE r.event_id = event.id AND b.is_reference = 1
                ORDER BY r.last_seen DESC LIMIT 1)
            WHERE EXISTS (
                SELECT 1 FROM raw_event r JOIN bookmaker b ON b.id = r.bookmaker_id
                WHERE r.event_id = event.id AND b.is_reference = 1)
            """
        )
    return stats


def _raw(conn: sqlite3.Connection, raw_event_id: int) -> sqlite3.Row:
    row = conn.execute(_RAW_SELECT + " WHERE r.id = ?", (raw_event_id,)).fetchone()
    if row is None:
        raise KeyError(f"raw event {raw_event_id} not found")
    return row


def link_manually(conn: sqlite3.Connection, raw_event_id: int, event_id: int) -> None:
    """Link from the Unmatched page; also learns the team aliases."""
    with conn:
        Matcher(conn).link(_raw(conn, raw_event_id), event_id)


def unlink(conn: sqlite3.Connection, raw_event_id: int) -> None:
    with conn:
        conn.execute("UPDATE raw_event SET event_id = NULL WHERE id = ?", (raw_event_id,))


def suggest_events(
    conn: sqlite3.Connection, raw_event_id: int, window: timedelta = timedelta(hours=24)
) -> list[Candidate]:
    """Candidates for manual linking: wider window, no thresholds.

    Events at the same kickoff come first: when the names are unknown
    (nicknames, another language) the time is the strongest clue.
    """
    cands = Matcher(conn).candidates(_raw(conn, raw_event_id), window)
    return sorted(cands, key=lambda c: (c.minutes_off > KICKOFF_WINDOW.total_seconds() / 60,
                                        -c.score))  # fmt: skip
