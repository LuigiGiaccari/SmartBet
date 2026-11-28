"""Command line: `smartbet --help`."""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

from smartbet import db
from smartbet.config import load_settings
from smartbet.pipeline import refresh
from smartbet.scrapers import available_scrapers


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="smartbet", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init-db", help="create the database tables")
    sub.add_parser("scrapers", help="list available scrapers")
    p_scrape = sub.add_parser("scrape", help="scrape, match events, detect opportunities")
    p_scrape.add_argument("names", nargs="*", help="scraper names (default: all)")
    sub.add_parser("opportunities", help="list open value bets and surebets")
    sub.add_parser("dashboard", help="open the web dashboard")
    args = parser.parse_args(argv)

    settings = load_settings()

    if args.cmd == "scrapers":
        print("\n".join(available_scrapers()))
        return 0

    if args.cmd == "dashboard":
        app = Path(__file__).with_name("dashboard.py")
        return subprocess.call([sys.executable, "-m", "streamlit", "run", str(app)])

    conn = db.connect(settings.db_path)
    db.init_db(conn)

    if args.cmd == "init-db":
        print(f"database ready at {settings.db_path}")
        return 0

    if args.cmd == "opportunities":
        rows = db.opportunities(conn)
        for o in rows:
            d = json.loads(o["details_json"])
            where = (
                f"{d['selection']} @ {d['price']} on {d['bookmaker']} (fair {d['fair_price']})"
                if o["type"] == "value"
                else " | ".join(f"{s} @ {leg['price']} {leg['bookmaker']}"
                                for s, leg in d["legs"].items())
            )  # fmt: skip
            print(
                f"{o['type']:7s} {o['edge']:+7.2%}  {o['kickoff'][:16]}  "
                f"{o['home']} - {o['away']}  {o['market']}: {where}"
            )
        print(f"{len(rows)} open opportunities")
        return 0

    names = args.names or available_scrapers()
    unknown = set(names) - set(available_scrapers())
    if unknown:
        parser.error(f"unknown scraper(s): {', '.join(sorted(unknown))}")
    result = asyncio.run(refresh(conn, names, settings))
    for r in result.runs:
        status = f"ok  {r.n_events:4d} events {r.n_odds:5d} odds" if r.ok else f"ERR {r.error}"
        print(f"{r.scraper:15s} {status}")
    m, d = result.matching, result.detection
    print(f"matching: {m.created} new events, {m.matched} linked, {m.unmatched} unmatched")
    print(f"opportunities: {d.value} value bets, {d.surebet} surebets open; {d.gone} gone")
    return 0 if all(r.ok for r in result.runs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
