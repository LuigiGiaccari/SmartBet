"""Streamlit dashboard. Start with `smartbet dashboard`."""

from __future__ import annotations

import asyncio

import pandas as pd
import streamlit as st

from smartbet import db
from smartbet.analysis.fair_odds import METHODS, fair_probs, overround
from smartbet.analysis.staking import suggested_stake
from smartbet.analysis.surebet import find_surebet, rounded_stakes
from smartbet.analysis.value import expected_value
from smartbet.config import load_settings
from smartbet.markets import SELECTIONS, parse_market_key
from smartbet.pipeline import run_scrapers
from smartbet.scrapers import available_scrapers

st.set_page_config(page_title="SmartBet", page_icon="🎯", layout="wide")
settings = load_settings()
conn = db.connect(settings.db_path)
db.init_db(conn)

# ---------------------------------------------------------------- sidebar
st.sidebar.title("SmartBet")
selected = st.sidebar.multiselect("Scrapers", available_scrapers(), default=available_scrapers())
if st.sidebar.button("Refresh odds", type="primary", use_container_width=True):
    with st.spinner("Scraping..."):
        results = asyncio.run(run_scrapers(conn, selected, settings))
    for r in results:
        if r.ok:
            st.sidebar.success(f"{r.scraper}: {r.n_events} events, {r.n_odds} odds")
        else:
            st.sidebar.error(f"{r.scraper}: {r.error}")
st.sidebar.caption(
    f"Min EV {settings.min_ev:.0%} · bankroll €{settings.bankroll:,.0f} · "
    f"Kelly ×{settings.kelly_fraction:g}"
)

tab_opp, tab_odds, tab_health, tab_calc = st.tabs(
    ["Opportunities", "Odds", "Scraper health", "Calculator"]
)

# ---------------------------------------------------------- opportunities
with tab_opp:
    st.info(
        "Opportunities appear once events are matched across bookmakers "
        "(PLAN.md, phases 4–5). Until then, use the **Calculator** tab."
    )

# ------------------------------------------------------------------- odds
with tab_odds:
    rows = db.latest_odds(conn)
    if not rows:
        st.write("No odds yet. Press **Refresh odds** in the sidebar.")
    else:
        df = pd.DataFrame([dict(r) for r in rows])
        c1, c2, c3 = st.columns(3)
        books = c1.multiselect("Bookmaker", sorted(df.bookmaker.unique()))
        markets = c2.multiselect("Market", sorted(df.market.unique()))
        team = c3.text_input("Team contains")
        if books:
            df = df[df.bookmaker.isin(books)]
        if markets:
            df = df[df.market.isin(markets)]
        if team:
            mask = df.home.str.contains(team, case=False) | df.away.str.contains(team, case=False)
            df = df[mask]
        wide = df.pivot_table(
            index=["kickoff", "bookmaker", "competition", "home", "away"],
            columns=["market", "selection"],
            values="price",
        )
        # Canonical order (1, X, 2 / UNDER, OVER) instead of alphabetical.
        wide = wide[
            sorted(
                wide.columns,
                key=lambda c: (c[0], SELECTIONS[parse_market_key(c[0])[0]].index(c[1])),
            )
        ]
        st.dataframe(wide, use_container_width=True)
        st.caption(f"{len(df)} prices. Team names are raw, as each bookmaker writes them.")

# ----------------------------------------------------------------- health
with tab_health:
    runs = db.recent_runs(conn)
    if runs:
        hdf = pd.DataFrame([dict(r) for r in runs])
        hdf["ok"] = hdf.ok.map({1: "✅", 0: "❌"}).fillna("…")
        st.dataframe(hdf, use_container_width=True, hide_index=True)
    else:
        st.write("No runs yet.")

# ------------------------------------------------------------- calculator
with tab_calc:
    st.subheader("Value bet & surebet calculator")
    kind = st.radio("Market", ["1X2", "2-way (Under/Over, GG/NG)"], horizontal=True)
    sels = ["1", "X", "2"] if kind == "1X2" else ["A", "B"]
    defaults_ref = [2.10, 3.40, 3.75] if kind == "1X2" else [1.95, 1.95]
    defaults_book = [2.25, 3.30, 3.60] if kind == "1X2" else [2.05, 1.85]

    method = st.selectbox("Margin removal", sorted(METHODS))
    cols = st.columns(len(sels))
    ref, book = {}, {}
    for col, s, r0, b0 in zip(cols, sels, defaults_ref, defaults_book, strict=True):
        ref[s] = col.number_input(f"Reference {s}", 1.01, 1000.0, r0, 0.01, key=f"r{kind}{s}")
        book[s] = col.number_input(f"Bookmaker {s}", 1.01, 1000.0, b0, 0.01, key=f"b{kind}{s}")

    probs = dict(zip(sels, fair_probs(list(ref.values()), method), strict=True))
    table = pd.DataFrame(
        {
            "fair prob": [probs[s] for s in sels],
            "fair odds": [1 / probs[s] for s in sels],
            "book odds": [book[s] for s in sels],
            "EV": [expected_value(book[s], probs[s]) for s in sels],
            "stake €": [
                suggested_stake(
                    probs[s],
                    book[s],
                    settings.bankroll,
                    settings.kelly_fraction,
                    settings.max_stake_pct,
                )
                for s in sels
            ],
        },
        index=sels,
    )
    st.dataframe(
        table.style.format(
            {
                "fair prob": "{:.1%}",
                "fair odds": "{:.2f}",
                "book odds": "{:.2f}",
                "EV": "{:+.2%}",
                "stake €": "{:.2f}",
            }
        ).map(lambda v: "color: green" if v >= settings.min_ev else "", subset=["EV"]),
        use_container_width=True,
    )
    st.caption(
        f"Reference margin {overround(list(ref.values())):.2%} · "
        f"bookmaker margin {overround(list(book.values())):.2%}"
    )

    sb = find_surebet({"reference": ref, "bookmaker": book}, sels)
    if sb:
        prices = {s: leg.price for s, leg in sb.legs.items()}
        total = st.number_input("Surebet total stake €", 10.0, 100000.0, 100.0, 10.0)
        rs = rounded_stakes(prices, total)
        st.success(f"Surebet! Guaranteed {sb.profit_pct:+.2%} before rounding.")
        st.table(
            pd.DataFrame(
                {
                    "book": [sb.legs[s].bookmaker for s in sels],
                    "odds": [prices[s] for s in sels],
                    "stake €": [rs.stakes[s] for s in sels],
                },
                index=sels,
            )
        )
        st.write(f"Worst-case profit after rounding: **€{rs.min_profit:.2f}**")
    else:
        st.write("No surebet between these two price sets.")
