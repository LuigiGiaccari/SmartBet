"""Find value bets and surebets among matched events and keep the
``opportunity`` table up to date.

Rules:
* only upcoming events, only odds scraped in the last ``max_odds_age_min``;
* value bets: Italian books vs the fair price of a reference (sharp) book,
  only on complete markets (1X2, Under/Over, GG/NG);
* surebets: best price per selection across all books (reference included);
* an opportunity not found on a refresh is marked ``gone``, so
  ``last_seen - detected_at`` tells how long it lasted.
"""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from smartbet.analysis.staking import suggested_stake
from smartbet.analysis.surebet import find_surebet, rounded_stakes
from smartbet.analysis.value import find_value_bets
from smartbet.config import Settings
from smartbet.markets import COMPLETE_MARKETS, SELECTIONS, parse_market_key

SUSPICIOUS_EDGE = 0.15  # edges this big are usually wrong matches or stale odds


@dataclass
class DetectStats:
    value: int = 0
    surebet: int = 0
    gone: int = 0


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat(timespec="seconds")


def detect(
    conn: sqlite3.Connection, settings: Settings | None = None, now: datetime | None = None
) -> DetectStats:
    settings = settings or Settings()
    now = now or datetime.now(UTC)
    ts = _iso(now)
    cutoff = _iso(now - timedelta(minutes=settings.max_odds_age_min))

    rows = conn.execute(
        """
        SELECT r.event_id, o.market, o.selection, o.price, b.name AS bookmaker, b.is_reference
        FROM odds o
        JOIN raw_event r ON r.id = o.raw_event_id
        JOIN bookmaker b ON b.id = r.bookmaker_id
        JOIN event e ON e.id = r.event_id
        WHERE b.enabled = 1 AND e.kickoff_utc > ? AND o.scraped_at >= ?
        """,
        (ts, cutoff),
    ).fetchall()

    # (event, market) -> bookmaker -> {selection: price}
    grouped: dict[tuple[int, str], dict[str, dict[str, float]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    references: set[str] = set()
    for r in rows:
        grouped[(r["event_id"], r["market"])][r["bookmaker"]][r["selection"]] = r["price"]
        if r["is_reference"]:
            references.add(r["bookmaker"])

    found: dict[str, tuple[str, int, str, dict, float]] = {}
    stats = DetectStats()
    for (event_id, market), books in grouped.items():
        mkt, _ = parse_market_key(market)
        if mkt not in COMPLETE_MARKETS:
            continue
        sels = list(SELECTIONS[mkt])
        complete = {b: p for b, p in books.items() if all(s in p for s in sels)}

        # ---- value bets against the first reference book with a full market
        ref_name = next((b for b in sorted(references) if b in complete), None)
        if ref_name:
            ref = {s: complete[ref_name][s] for s in sels}
            offers = {b: p for b, p in books.items() if b not in references}
            for vb in find_value_bets(ref, offers, settings.min_ev):
                key = f"value:{event_id}:{market}:{vb.selection}:{vb.bookmaker}"
                details = {
                    "bookmaker": vb.bookmaker,
                    "selection": vb.selection,
                    "price": vb.price,
                    "fair_prob": round(vb.fair_prob, 4),
                    "fair_price": round(vb.fair_price, 3),
                    "reference": ref_name,
                    "reference_price": ref[vb.selection],
                    "stake": suggested_stake(
                        vb.fair_prob,
                        vb.price,
                        settings.bankroll,
                        settings.kelly_fraction,
                        settings.max_stake_pct,
                    ),
                    "suspicious": vb.ev >= SUSPICIOUS_EDGE,
                }
                found[key] = ("value", event_id, market, details, vb.ev)
                stats.value += 1

        # ---- surebets across all books
        sb = find_surebet(books, sels)
        if sb:
            prices = {s: leg.price for s, leg in sb.legs.items()}
            rs = rounded_stakes(prices, 100.0)
            details = {
                "legs": {s: {"bookmaker": leg.bookmaker, "price": leg.price}
                         for s, leg in sb.legs.items()},
                "stakes_per_100": rs.stakes,
                "min_profit_per_100": round(rs.min_profit, 2),
                "suspicious": sb.profit_pct >= SUSPICIOUS_EDGE,
            }  # fmt: skip
            key = f"surebet:{event_id}:{market}"
            found[key] = ("surebet", event_id, market, details, sb.profit_pct)
            stats.surebet += 1

    with conn:
        for key, (typ, event_id, market, details, edge) in found.items():
            conn.execute(
                """
                INSERT INTO opportunity(opp_key, type, event_id, market, details_json, edge,
                                        max_edge, detected_at, last_seen, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open')
                ON CONFLICT(opp_key) DO UPDATE SET
                    details_json = excluded.details_json,
                    edge         = excluded.edge,
                    max_edge     = MAX(opportunity.max_edge, excluded.edge),
                    last_seen    = excluded.last_seen,
                    -- reappearing after being gone counts as a new sighting
                    detected_at  = CASE WHEN opportunity.status = 'gone'
                                        THEN excluded.detected_at
                                        ELSE opportunity.detected_at END,
                    status       = 'open'
                """,
                (key, typ, event_id, market, json.dumps(details), edge, edge, ts, ts),
            )
        open_keys = [r["opp_key"] for r in conn.execute(
            "SELECT opp_key FROM opportunity WHERE status = 'open'"
        )]  # fmt: skip
        for key in open_keys:
            if key not in found:
                conn.execute("UPDATE opportunity SET status = 'gone' WHERE opp_key = ?", (key,))
                stats.gone += 1
    return stats
