"""Streamlit dashboard. Start with `smartbet dashboard`."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from smartbet import db
from smartbet.analysis.fair_odds import METHODS, fair_probs, overround
from smartbet.analysis.staking import suggested_stake
from smartbet.analysis.surebet import find_surebet, rounded_stakes
from smartbet.analysis.value import expected_value
from smartbet.config import load_settings
from smartbet.markets import COMPLETE_MARKETS, SELECTIONS, parse_market_key
from smartbet.matching.matcher import link_manually, suggest_events
from smartbet.opportunities import detect
from smartbet.pipeline import refresh
from smartbet.scrapers import available_scrapers

ROME = ZoneInfo("Europe/Rome")

st.set_page_config(page_title="SmartBet", page_icon="🎯", layout="wide")
settings = load_settings()
conn = db.connect(settings.db_path)
db.init_db(conn)


def kick(ts: str) -> str:
    """Kickoff in Italian time, e.g. 'Sun 29/11 20:00'."""
    return datetime.fromisoformat(ts).astimezone(ROME).strftime("%a %d/%m %H:%M")


def minutes_between(start: str, end: str | None = None) -> int:
    t1 = datetime.fromisoformat(end) if end else datetime.now(UTC)
    return int((t1 - datetime.fromisoformat(start)).total_seconds() // 60)


def column_order(cols: pd.Index) -> list:
    """Canonical order (1, X, 2 / UNDER, OVER) instead of alphabetical."""
    return sorted(cols, key=lambda c: (c[0], SELECTIONS[parse_market_key(c[0])[0]].index(c[1])))


def describe_bet(o: dict, d: dict) -> tuple[str, str]:
    """(bet, bookmaker) columns for an opportunity row."""
    if o["type"] == "value":
        return f"{d['selection']} @ {d['price']:.2f}", d["bookmaker"]
    bet = " · ".join(
        f"{s} @ {leg['price']:.2f} ({leg['bookmaker']})" for s, leg in d["legs"].items()
    )
    return bet, ", ".join(sorted({leg["bookmaker"] for leg in d["legs"].values()}))


# ---------------------------------------------------------------- sidebar
st.sidebar.title("SmartBet")
selected = st.sidebar.multiselect("Scrapers", available_scrapers(), default=available_scrapers())
if st.sidebar.button("Refresh odds", type="primary", use_container_width=True):
    with st.spinner("Scraping, matching, analysing..."):
        result = asyncio.run(refresh(conn, selected, settings))
    for r in result.runs:
        if r.ok:
            st.sidebar.success(f"{r.scraper}: {r.n_events} events, {r.n_odds} odds")
        else:
            st.sidebar.error(f"{r.scraper}: {r.error}")
    m = result.matching
    st.sidebar.info(f"Matching: {m.created} new, {m.matched} linked, {m.unmatched} unmatched")
st.sidebar.caption(
    f"Min EV {settings.min_ev:.0%} · bankroll €{settings.bankroll:,.0f} · "
    f"Kelly ×{settings.kelly_fraction:g} · odds max age {settings.max_odds_age_min} min"
)

events = db.upcoming_events(conn)
event_label = {
    e["event_id"]: f"{kick(e['kickoff'])} · {e['home']} – {e['away']} ({e['competition']})"
    for e in events
}
unmatched = db.unmatched_raw_events(conn)

tab_opp, tab_event, tab_unmatched, tab_odds, tab_health, tab_calc = st.tabs(
    [
        "Opportunities",
        "Event view",
        f"Unmatched ({len(unmatched)})",
        "Raw odds",
        "Scraper health",
        "Calculator",
    ]
)

# ---------------------------------------------------------- opportunities
with tab_opp:
    opps = [dict(o) for o in db.opportunities(conn, "open")]
    c1, c2, c3 = st.columns(3)
    c1.metric("Value bets", sum(o["type"] == "value" for o in opps))
    c2.metric("Surebets", sum(o["type"] == "surebet" for o in opps))
    c3.metric("Upcoming matched events", len(events))

    if not opps:
        st.write("No open opportunities right now. Press **Refresh odds** in the sidebar.")
    else:
        show = st.radio("Show", ["All", "Value bets", "Surebets"], horizontal=True)
        rows = []
        for o in opps:
            if show == "Value bets" and o["type"] != "value":
                continue
            if show == "Surebets" and o["type"] != "surebet":
                continue
            d = json.loads(o["details_json"])
            bet, book = describe_bet(o, d)
            if o["type"] == "value":
                fair, stake = d["fair_price"], f"€{d['stake']:.2f}"
            else:
                fair = None
                stake = " · ".join(f"{s}: €{v:.0f}" for s, v in d["stakes_per_100"].items())
            rows.append(
                {
                    "": "⚠️" if d.get("suspicious") else "",
                    "Type": "Value" if o["type"] == "value" else "Surebet",
                    "Edge %": o["edge"] * 100,
                    "Kickoff": kick(o["kickoff"]),
                    "Match": f"{o['home']} – {o['away']}",
                    "Market": o["market"],
                    "Bet": bet,
                    "Bookmaker": book,
                    "Fair odds": fair,
                    "Stake": stake,
                    "Open (min)": minutes_between(o["detected_at"]),
                }
            )
        st.dataframe(
            pd.DataFrame(rows),
            hide_index=True,
            use_container_width=True,
            column_config={
                "Edge %": st.column_config.NumberColumn(format="%.2f%%"),
                "Fair odds": st.column_config.NumberColumn(format="%.2f"),
            },
        )
        st.caption(
            "Value: EV vs the reference bookmaker's fair price; stake = fractional Kelly. "
            "Surebet: guaranteed profit; stakes shown per €100. ⚠️ = edge ≥ 15%, "
            "usually a wrong match or stale odds: check before trusting it."
        )

    gone = [dict(o) for o in db.opportunities(conn, "gone")]
    with st.expander(f"Gone ({len(gone)}): how long did they last?"):
        if gone:
            gdf = pd.DataFrame(
                [
                    {
                        "Type": o["type"],
                        "Match": f"{o['home']} – {o['away']}",
                        "Market": o["market"],
                        "Bet": describe_bet(o, json.loads(o["details_json"]))[0],
                        "Max edge %": o["max_edge"] * 100,
                        "Seen at": kick(o["detected_at"]),
                        "Lasted (min)": minutes_between(o["detected_at"], o["last_seen"]),
                    }
                    for o in sorted(gone, key=lambda o: o["last_seen"], reverse=True)[:200]
                ]
            )
            st.dataframe(
                gdf,
                hide_index=True,
                use_container_width=True,
                column_config={"Max edge %": st.column_config.NumberColumn(format="%.2f%%")},
            )
        else:
            st.write("Nothing yet.")

# ------------------------------------------------------------- event view
with tab_event:
    if not events:
        st.write("No matched upcoming events yet.")
    else:
        eid = st.selectbox("Match", list(event_label), format_func=event_label.get)
        odds = pd.DataFrame([dict(r) for r in db.event_odds(conn, eid)])
        refs = set(odds.loc[odds.is_reference == 1, "bookmaker"])
        odds["bookmaker"] = odds.bookmaker.map(lambda b: f"★ {b}" if b in refs else b)
        grid = odds.pivot_table(index="bookmaker", columns=["market", "selection"], values="price")
        grid = grid[column_order(grid.columns)]
        book_rows = list(grid.index)

        # Fair odds row from the (first) reference bookmaker.
        ref_rows = [b for b in book_rows if b.startswith("★ ")]
        if ref_rows:
            fair_row = {}
            for market in grid.columns.get_level_values(0).unique():
                mkt, _ = parse_market_key(market)
                prices = grid.loc[ref_rows[0], market]
                if mkt in COMPLETE_MARKETS and prices.notna().all():
                    sels = list(prices.index)
                    for s, p in zip(sels, fair_probs(list(prices.values)), strict=True):
                        fair_row[(market, s)] = 1 / p
            grid.loc["= fair odds"] = pd.Series(fair_row)

        st.dataframe(
            grid.style.format("{:.2f}", na_rep="–").highlight_max(
                axis=0, subset=pd.IndexSlice[book_rows, :], color="#c8e6c9"
            ),
            use_container_width=True,
        )
        st.caption("★ = reference (sharp) bookmaker. Green = best price per selection.")
        mine = [o for o in db.opportunities(conn, "open") if o["event_id"] == eid]
        for o in mine:
            bet, book = describe_bet(o, json.loads(o["details_json"]))
            st.success(f"{o['type'].title()} · {o['market']} · {bet} · {book} · {o['edge']:+.2%}")

# -------------------------------------------------------------- unmatched
with tab_unmatched:
    st.write(
        "Bookmaker listings that couldn't be linked to a reference event automatically. "
        "Linking one teaches SmartBet the team spellings, so it won't ask again."
    )
    if not unmatched:
        st.success("Everything is matched.")
    for r in unmatched:
        with st.container(border=True):
            st.markdown(
                f"**{r['home']} – {r['away']}** · {r['bookmaker']} · "
                f"{r['competition']} · {kick(r['kickoff'])}"
            )
            cands = suggest_events(conn, r["id"])
            if not cands:
                st.caption(
                    "No reference event within ±24 h: probably not offered by the "
                    "reference bookmaker. It will be ignored."
                )
                continue
            options = {
                c.event_id: f"{event_label.get(c.event_id, f'event {c.event_id}')} "
                f"· similarity {c.score:.0f}"
                for c in cands
            }
            col1, col2 = st.columns([5, 1])
            choice = col1.selectbox(
                "Link to",
                list(options),
                format_func=options.get,
                index=None,
                placeholder="Choose the matching event (same kickoff listed first)",
                key=f"unm{r['id']}",
            )
            if col2.button(
                "Link", key=f"lnk{r['id']}", use_container_width=True, disabled=choice is None
            ):
                link_manually(conn, r["id"], choice)
                detect(conn, settings)
                st.rerun()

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
        wide = wide[column_order(wide.columns)]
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
