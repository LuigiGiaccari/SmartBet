# SmartBet

Personal tool: scrapes odds from Italian bookmakers, compares them with sharp
reference odds, and lists value bets and surebets in a Streamlit dashboard.

See [PLAN.md](PLAN.md) for the full plan and roadmap.

## Quick start

Requires Python 3.11+.

```bash
git clone https://github.com/LuigiGiaccari/smartbet.git
cd smartbet
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env             # optional: tweak thresholds
smartbet scrape                  # fills data/smartbet.db
smartbet dashboard               # opens http://localhost:8501
```

Right now only **demo scrapers** exist (`demo_sharp`, `demo_book_a`,
`demo_book_b`): synthetic odds for a handful of Serie A / Premier League
matches, with different team spellings per book, so the whole flow (scrape →
match → value bets / surebets → dashboard) works without network access.

## Dashboard

| Tab | What it shows |
|---|---|
| Opportunities | Open value bets and surebets, edge, suggested stake, how long they've been open. "Gone" lists past ones and how long they lasted |
| Event view | One match: every bookmaker's prices side by side, best price highlighted, fair odds row |
| Unmatched | Listings the matcher couldn't link; pick the right match and click Link (it learns the spelling) |
| Raw odds | Everything scraped, as each bookmaker writes it |
| Scraper health | Last runs, errors, counts |
| Calculator | Type odds by hand: fair odds, EV, Kelly stake, surebet stakes |

## Recon of a real bookmaker (run from Italy)

Italian bookmaker sites block foreign IPs, so this step runs on your PC:

```bash
pip install -e ".[browser]"
playwright install chromium
python scripts/recon.py sisal      # also: snai, eurobet, goldbet, lottomatica, ...
```

A browser opens: accept cookies, open Calcio → Serie A, one single match, then
Premier League, and close the window. The JSON responses the site loaded are
saved in `recon/sisal/` with an `index.md` ranking them. Commit and push that
folder; the scraper is written from it. Don't log in during recon.

## Commands

| Command | What it does |
|---|---|
| `smartbet scrapers` | List available scrapers |
| `smartbet scrape [names...]` | Scrape (default: all), match events, detect opportunities |
| `smartbet opportunities` | List open value bets and surebets |
| `smartbet init-db` | Create the database tables |
| `smartbet dashboard` | Start the web dashboard |
| `pytest` | Run the tests |
| `ruff check . && ruff format .` | Lint and format |

## Layout

```
src/smartbet/
  scrapers/   one module per bookmaker (+ base interface, polite HTTP client, demo)
  analysis/   fair odds, value bets, surebets, staking (pure functions)
  matching/   team-name normalization and event matching
  opportunities.py  value bet / surebet detection and lifecycle
  db.py       SQLite schema and queries
  pipeline.py run scrapers and store results
  dashboard.py, cli.py
scripts/recon.py  capture a bookmaker's hidden API traffic (run from Italy)
tests/        unit tests; tests/fixtures/<bookmaker>/ holds saved real responses
docs/bookmakers/  recon notes per bookmaker
```

Personal use only. Gamble responsibly.
