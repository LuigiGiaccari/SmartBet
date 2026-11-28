"""Refresh = run scrapers -> match events across books -> detect opportunities."""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass

from smartbet import db
from smartbet.config import Settings
from smartbet.matching.matcher import MatchStats, match_all
from smartbet.opportunities import DetectStats, detect
from smartbet.scrapers import get_scraper


@dataclass(frozen=True)
class RunResult:
    scraper: str
    ok: bool
    n_events: int = 0
    n_odds: int = 0
    error: str | None = None


async def run_scraper(
    conn: sqlite3.Connection, name: str, settings: Settings | None = None
) -> RunResult:
    cls = get_scraper(name)
    scraper = cls(settings)
    bookmaker_id = db.get_or_create_bookmaker(conn, cls.name, cls.is_reference)
    run_id = db.start_run(conn, bookmaker_id)
    try:
        events = await scraper.fetch()
        n_events, n_odds = db.save_scrape(conn, bookmaker_id, events)
    except Exception as exc:  # one broken site must not stop the others
        error = f"{type(exc).__name__}: {exc}"
        db.finish_run(conn, run_id, ok=False, error=error)
        return RunResult(name, ok=False, error=error)
    db.finish_run(conn, run_id, ok=True, n_events=n_events, n_odds=n_odds)
    return RunResult(name, ok=True, n_events=n_events, n_odds=n_odds)


async def run_scrapers(
    conn: sqlite3.Connection, names: Iterable[str], settings: Settings | None = None
) -> list[RunResult]:
    """Run scrapers concurrently (each bookmaker is a different site)."""
    return list(await asyncio.gather(*(run_scraper(conn, n, settings) for n in names)))


@dataclass(frozen=True)
class RefreshResult:
    runs: list[RunResult]
    matching: MatchStats
    detection: DetectStats


async def refresh(
    conn: sqlite3.Connection, names: Iterable[str], settings: Settings | None = None
) -> RefreshResult:
    runs = await run_scrapers(conn, names, settings)
    matching = match_all(conn)
    detection = detect(conn, settings)
    return RefreshResult(runs, matching, detection)
