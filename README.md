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
matches, so everything can be developed and tested without network access.
Real Italian bookmakers are added in Phase 1–2.

## Commands

| Command | What it does |
|---|---|
| `smartbet scrapers` | List available scrapers |
| `smartbet scrape [names...]` | Run scrapers (default: all) and store odds |
| `smartbet init-db` | Create the database tables |
| `smartbet dashboard` | Start the web dashboard |
| `pytest` | Run the tests |
| `ruff check . && ruff format .` | Lint and format |

## Layout

```
src/smartbet/
  scrapers/   one module per bookmaker (+ base interface, polite HTTP client, demo)
  analysis/   fair odds, value bets, surebets, staking (pure functions)
  matching/   team-name normalization (event matching comes in Phase 4)
  db.py       SQLite schema and queries
  pipeline.py run scrapers and store results
  dashboard.py, cli.py
tests/        unit tests; tests/fixtures/<bookmaker>/ holds saved real responses
docs/bookmakers/  recon notes per bookmaker
```

Personal use only. Gamble responsibly.
