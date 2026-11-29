# SmartBet — Project Plan

Personal tool that scrapes odds from Italian bookmakers, compares them against a
"sharp" reference, and shows **value bets** and **surebets** in a simple web
dashboard.

Not a product. Optimise for: simple, easy to fix when a site changes, runs on a
home PC.

---

## 1. Scope

### In scope (v1)
- **Sport:** football (soccer), **pre-match only** (no live betting).
- **Competitions:** Serie A, Serie B, Premier League, La Liga, Bundesliga,
  Ligue 1, Champions League. Add more later.
- **Markets:**
  | Canonical key | Italian name | Selections |
  |---|---|---|
  | `1X2` | Esito finale | `1`, `X`, `2` |
  | `OU_2.5` (also 1.5, 3.5) | Under/Over | `UNDER`, `OVER` |
  | `BTTS` | Goal/NoGoal (GG/NG) | `YES`, `NO` |
  | `DC` (later) | Doppia chance | `1X`, `12`, `X2` |
- **Bookmakers (Italian, ADM-licensed):** trial with the 2 easiest to scrape, grow to ~8 later.
  Candidates: Sisal, Snai, Eurobet, Goldbet, Lottomatica, Planetwin365,
  Betflag, William Hill IT, bet365 IT (hardest; leave for last).
- **Reference ("sharp") odds:** Pinnacle public odds and/or Betfair Exchange.
  To be verified in Phase 1.

### Out of scope (v1)
- Live betting, automatic bet placement, user accounts, mobile app, cloud
  hosting.

---

## 2. Architecture

```
 ┌──────────────┐   every 2–5 min    ┌──────────────────────┐
 │  Scheduler   │ ─────────────────▶ │ Scrapers (1 per book)│
 └──────────────┘                    │ httpx / Playwright   │
                                     └──────────┬───────────┘
                                                │ RawEvent + RawOdds
                                                ▼
                                     ┌──────────────────────┐
                                     │ Normalizer + Matcher │  team aliases,
                                     │ (canonical events)   │  kickoff window
                                     └──────────┬───────────┘
                                                ▼
                                     ┌──────────────────────┐
                                     │   SQLite database    │
                                     └──────────┬───────────┘
                                                ▼
                                     ┌──────────────────────┐
                                     │ Analysis: value bets,│
                                     │ surebets, staking    │
                                     └─────┬──────────┬─────┘
                                           ▼          ▼
                                    Streamlit     Telegram
                                    dashboard     alerts
```

### Tech stack
| Concern | Choice | Why |
|---|---|---|
| Language | Python 3.12 | Best scraping ecosystem |
| Package mgmt | `uv` (or plain `pip` + venv) | Fast, simple |
| HTTP | `httpx` (async) | Hits the hidden JSON APIs directly |
| Browser (only if needed) | `playwright` | Sites with anti-bot protection |
| DB | SQLite + `sqlmodel` (or plain `sqlite3`) | Zero setup |
| Fuzzy matching | `rapidfuzz` | Team-name matching |
| Scheduler | `APScheduler` | In-process, simple |
| UI | `streamlit` | A dashboard in ~100 lines |
| Alerts | Telegram bot (`httpx` call) | Free, works on phone |
| Quality | `pytest`, `ruff` | Tests on saved fixtures |

---

## 3. Project structure

```
SmartBet/
├── PLAN.md
├── README.md
├── pyproject.toml
├── .env.example              # TELEGRAM_TOKEN, thresholds, ...
├── src/smartbet/
│   ├── config.py             # settings from .env
│   ├── db.py                 # engine, session, migrations-lite
│   ├── models.py             # tables (see §4)
│   ├── markets.py            # canonical markets/selections enums
│   ├── scrapers/
│   │   ├── base.py           # Scraper interface, RawEvent, RawOdds
│   │   ├── http.py           # shared client: rate limit, retries, headers
│   │   ├── demo.py           # synthetic books for offline development
│   │   ├── sisal.py
│   │   ├── snai.py
│   │   └── ...
│   ├── reference/
│   │   ├── pinnacle.py
│   │   └── betfair.py
│   ├── matching/
│   │   ├── normalize.py      # clean team names
│   │   └── matcher.py        # raw event → canonical event
│   ├── analysis/
│   │   ├── fair_odds.py      # margin removal
│   │   ├── value.py          # EV detection
│   │   ├── surebet.py        # arbitrage detection
│   │   └── staking.py        # Kelly, surebet stakes
│   ├── notify/telegram.py
│   ├── pipeline.py           # run scrapers, store results, record runs
│   ├── dashboard.py          # Streamlit UI
│   └── cli.py                # `smartbet scrape sisal`, `smartbet dashboard`
├── docs/bookmakers/          # one recon note per bookmaker
├── tests/
│   ├── fixtures/<book>/*.json  # saved real responses
│   └── test_*.py
└── data/                     # smartbet.db (gitignored)
```

---

## 4. Data model

```
bookmaker      (id, name, is_reference, enabled)
competition    (id, canonical_name, country)
team           (id, canonical_name)
team_alias     (id, team_id, bookmaker_id NULL, alias)   -- learned + manual
event          (id, competition_id, home_team_id, away_team_id, kickoff_utc)

raw_event      (id, bookmaker_id, external_id, competition_raw,
                home_raw, away_raw, kickoff_utc, event_id NULL,
                first_seen, last_seen)                    -- UNIQUE(bookmaker_id, external_id)

odds           (id, raw_event_id, market, line NULL, selection,
                price, scraped_at)                        -- latest value per key
odds_history   (same columns, append-only; optional, for line movement / CLV)

opportunity    (id, type['value'|'surebet'], event_id, market, line,
                details_json, edge_pct, detected_at, last_seen,
                notified_at NULL, status['open'|'gone'])

bet            (id, opportunity_id NULL, bookmaker_id, event_id, market,
                selection, price, stake, placed_at, result, pnl)  -- Phase 9
scraper_run    (id, bookmaker_id, started_at, finished_at, ok,
                n_events, n_odds, error)                  -- health monitoring
```

---

## 5. Scraper design

### Interface
```python
class Scraper(ABC):
    name: str                       # "sisal"
    async def fetch(self) -> list[RawEventOdds]: ...   # network
    # parsing is a PURE function, tested against saved fixtures:
    def parse(self, payload: dict) -> list[RawEventOdds]: ...
```
`RawEventOdds` = bookmaker, external_id, competition, home, away, kickoff_utc,
list of `(market, line, selection, price)` already mapped to canonical keys.

### How to reverse-engineer a bookmaker (repeat per site)
1. Open the site from an **Italian IP**, Chrome DevTools → Network →
   Fetch/XHR, clear, then open a Serie A page and one match.
2. Find the responses containing odds. Note: URL, method, query params,
   required headers/cookies, pagination, IDs for sport/competition/market.
3. Reproduce it with `curl` / `httpx`. If it fails → check headers, cookies,
   tokens; if protected by heavy anti-bot → mark as *Playwright*.
4. Save 2–3 real responses to `tests/fixtures/<book>/`.
5. Write `docs/bookmakers/<book>.md`: endpoints, market code mapping
   (e.g. which internal code means "U/O 2.5"), quirks.
6. Implement `parse()` + tests on fixtures first, then `fetch()`.

### Politeness & robustness
- Max ~1 request/second per bookmaker, random jitter, realistic headers.
- Fetch per competition, not per match, wherever the API allows.
- Back off on 403/429; disable a scraper after N consecutive failures and
  show it red in the dashboard.
- Each run recorded in `scraper_run`.

---

## 6. Event matching

Goal: "Inter - Milan" on Sisal, "FC Internazionale v AC Milan" on Snai →
same `event`.

1. **Normalize names:** lowercase, strip accents/punctuation, remove noise
   tokens (`fc`, `ac`, `as`, `calcio`, `1909`, `ssc`, ...).
2. **Alias lookup:** exact hit in `team_alias` → done.
3. **Candidate search:** canonical events with kickoff within **±15 min**.
4. **Fuzzy score:** `rapidfuzz.token_set_ratio` on home and away; accept if
   both ≥ 85 → store new aliases automatically.
5. **Otherwise:** leave `raw_event.event_id = NULL` → appears in the
   dashboard's *Unmatched* page, where one click links it (creates alias).
6. Reference bookmaker (Pinnacle) defines canonical events/teams by default.

Expect a lot of manual linking in week 1, almost none after.

---

## 7. Analysis math

Odds `o` (decimal). Implied probability `p = 1/o`.

- **Margin (overround):** `M = Σ 1/o_i − 1`.
- **Fair probabilities from the reference book** (remove margin):
  - multiplicative: `p_i = (1/o_i) / Σ(1/o_j)` (start with this)
  - power / Shin methods later (better for favourite–longshot bias).
- **Value bet:** for each Italian book's price `o` on selection i:
  `EV = p_fair_i · o − 1`. Flag if `EV ≥ MIN_EV` (default 2%) and the
  reference odds are fresh (< 5 min old).
- **Surebet:** best price per selection across books;
  `S = Σ 1/o_best_i`. If `S < 1` → profit `= 1/S − 1`.
  Stakes for bankroll B: `stake_i = B · (1/o_i) / S`.
- **Staking for value bets:** fractional Kelly
  `f = (p·o − 1)/(o − 1)`, use **¼ Kelly**, capped at e.g. 2% of bankroll.
- Rounding: Italian books often need stakes in whole euros (min €2) → round
  and recompute profit.

All of this in pure functions with unit tests.

---

## 8. Dashboard (Streamlit)

Pages:
1. **Opportunities** — table of open value bets / surebets: event, kickoff,
   market, book, price, fair price, EV %, suggested stake, age. Filters.
2. **Event view** — one match, odds grid (rows = selections, cols = books),
   best price highlighted.
3. **Unmatched** — raw events not linked; pick the canonical event.
4. **Scraper health** — last run, status, events/odds counts, errors.
5. **Bets** (Phase 9) — log bets, P&L, CLV.

---

## 9. Phases & milestones

Effort assumes part-time, evenings/weekends. "d" = focused working day.

| # | Phase | Effort | Done when |
|---|---|---|---|
| 0 | **Setup**: pyproject, venv, ruff, pytest, folders, config, DB tables | 0.5–1 d | `pytest` green, `smartbet --help` works |
| 1 | **Recon**: investigate 4–5 Italian books + Pinnacle/Betfair, save fixtures, write `docs/bookmakers/*.md`, pick first 2 books (easiest JSON APIs) | 2–3 d | Each candidate rated *easy / medium / Playwright / skip* |
| 2 | **Core + first scraper**: base classes, shared HTTP client, scraper #1, write to DB | 3–4 d | `smartbet scrape <book>` fills DB with Serie A 1X2 + O/U |
| 3 | **Reference odds**: Pinnacle (or Betfair) scraper | 1–2 d | Reference odds stored for same competitions |
| 4 | **Matching** | 3–5 d | ≥ 95% of raw events auto-matched for 2 books |
| 5 | **Analysis**: fair odds, value, surebet, staking + tests | 1–2 d | Opportunities table populated |
| 6 | **Dashboard** pages 1–4 | 2–3 d | Usable daily from browser |
| 7 | **Scheduler + Telegram alerts** | 1–2 d | Runs unattended, phone gets alerts (deduplicated) |
| — | **MVP reached** | **~15–22 d** | |
| 8 | **More bookmakers** (one at a time) | 1–3 d each (Playwright: 3–5) | 6–8 books live |
| 9 | **Bet tracker + CLV + odds history** (optional) | 2–3 d | P&L and closing-line value visible |

**Total to a comfortable personal tool: ~4–7 weeks part-time.**
Afterwards: ~1–3 h/week of maintenance when sites change.

---

## 10. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Site changes break a scraper | Fixture tests + health page + one-file-per-book makes fixes quick |
| Anti-bot / IP blocks | Low request rate, per-competition fetching, Playwright only where needed, home IP |
| Geoblocking (needs Italian IP) | Run on home PC / Raspberry Pi in Italy |
| Reference odds unavailable | Fall back to Betfair Exchange, or to "best-of-market average" as fair price |
| Wrong matches → fake opportunities | Kickoff window + high fuzzy threshold + manual review; flag EV > 15% as suspicious |
| Stale odds → fake opportunities | Ignore odds older than X min; show age everywhere |
| Account limitation (*limitazione*) by bookmakers | Not a code problem — vary stakes, round amounts, don't only bet value |
| ToS of bookmakers forbid scraping | Personal use only, low volume, no redistribution of data |

---

## 11. Decisions

| Topic | Decision |
|---|---|
| Purpose | **Trial** to check that the idea works; no real betting yet |
| Bookmaker accounts | None. Not needed: odds pages are public. Pick bookmakers by **ease of scraping**, not by account |
| Interface | Web app only (Streamlit). No Telegram alerts for now |
| Refresh | Manual "Refresh" button in the dashboard (+ optional auto-refresh every few min); no background scheduler for the trial |
| Bet tracker | Skipped for the trial. Instead, log opportunities so we can later check if they were "real" (did the price beat the closing line?) |
| Thresholds | `MIN_EV = 2%`, ¼ Kelly on a notional €1000 bankroll (display only) |
| Competitions | Serie A + Premier League for the trial (well covered everywhere) |

---

## 12. Trial scope (what "it works" means)

Reduced version of the phases above:

| Step | Phases | Effort |
|---|---|---|
| Setup | 0 | 0.5–1 d |
| Recon of ~5 books, pick the **2 easiest** + reference | 1 | 2–3 d |
| Core, 2 scrapers, reference scraper | 2, 3 | 4–6 d |
| Matching (Serie A + PL only → small, manageable) | 4 | 2–3 d |
| Analysis | 5 | 1–2 d |
| Dashboard: Opportunities, Event view, Unmatched, Health | 6 | 2–3 d |
| **Trial total** | | **~12–18 d part-time (≈ 3–4 weeks)** |

Phases 7 (alerts/scheduler) and 9 (bet tracker) are deferred. Phase 8 (more
books) only if the trial looks promising.

**Success criteria for the trial**
1. Odds from 2 Italian books + reference refreshed with one click, < 1 min.
2. ≥ 95% of Serie A / PL events auto-matched across all three sources.
3. Dashboard shows value bets / surebets with correct math (unit-tested).
4. After ~2 weeks of observing: how many opportunities per day, typical EV,
   how long they last, and how many survive until kickoff (closing line).
   → This answers "is it worth building further?"

---

## 13. Progress

- [x] **Phase 0**: project skeleton, DB, scraper interface, polite HTTP client,
      odds math (fair odds, EV, surebets, Kelly), demo scrapers, CLI.
- [x] **Phase 4**: event matching (normalization, abbreviations, fuzzy scores,
      kickoff window, learned aliases, ambiguity guard, manual linking).
- [x] **Phase 5**: opportunity detection with lifecycle (open → gone, how long
      it lasted, max edge), stale-odds and past-event filters, ⚠️ flag ≥ 15%.
- [x] **Phase 6**: dashboard — Opportunities, Event view, Unmatched, Raw odds,
      Scraper health, Calculator.
- [x] **Phase 1 tooling**: `scripts/recon.py` records a bookmaker's JSON
      traffic with a real browser.
- [x] **Phase 1** (2026-11-29): recon from the PC for Sisal, Snai, Eurobet,
      Goldbet, Pinnacle, Betfair. Ratings in `docs/bookmakers/`: Sisal and
      Goldbet have clean JSON but refuse plain HTTP and headless browsers
      (Playwright, visible window); Eurobet medium; Snai skip for now;
      Pinnacle unreachable from Italy → Betfair Exchange is the reference.
- [x] **Phase 2–3** (2026-11-29): `sisal`, `goldbet` and `betfair` (reference)
      scrapers; pure parsers tested on saved responses; `fetch()` loads the
      public page in Chromium and keeps the site's own JSON response
      (`scrapers/browser.py`). First real run: 17 reference events, all
      Premier League and near-term Serie A matches linked across 3 books, no
      team-name fixes needed.
- [x] Reference covers 1X2 and O/U 1.5 / 2.5 / 3.5 (Betfair market dropdown).
- [x] Visible browser windows for Sisal/Goldbet are acceptable (user, 2026-11-29).
- [ ] Sisal's CDN blocked the PC on 2026-11-29 after heavy recon; check it recovers.
- [ ] Trial: ~2 weeks of observation (success criteria in §12).
