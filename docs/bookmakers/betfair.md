# Betfair Exchange (reference)

- Site: https://www.betfair.it/exchange/plus/it/calcio
- Recon date: 2026-11-29 (from the PC, Italian IP)
- Rating: **easy** with a headless browser (public read-only data, no login)
- Needs Italian IP: no idea (betfair.it used)
- Scraper: `src/smartbet/scrapers/betfair.py` (implemented, `is_reference = True`)

Used as the reference instead of Pinnacle, which can't be reached from Italy (see `pinnacle.md`).

## Endpoints

| Purpose | Method + URL | Params / headers | Notes |
|---|---|---|---|
| Competition navigation | GET `apieds.betfair.it/api/eds/navigation-aggregator/v2?competitionId=81` | site's public app key in `_ak` | Serie A `81`, Premier League `10932509` |
| Prices for listed markets | GET `ero.betfair.it/www/sports/exchange/readonly/v1/bymarket?...&marketIds=...&currencyCode=EUR` | `_ak` | the scraper just captures what the page loads |

## Market mapping

| Bookmaker code / name | Canonical market | Selections mapping |
|---|---|---|
| `MATCH_ODDS` ("Esito Finale") | `1X2` | runner = home name → `1`, away → `2`, "Pareggio" → `X` |
| `OVER_UNDER_15` / `_25` / `_35` | `OU_1.5` / `OU_2.5` / `OU_3.5` | runner "Under 2,5 goal" → `UNDER`, "Over 2,5 goal" → `OVER` |
| `BOTH_TEAMS_TO_SCORE` | `BTTS` | in the same dropdown ("Goal per entrambe le squadre"), not implemented |

## Quirks

- Exchange prices: we take the best **back** price; overround ~1–3%. Commission (~5% on winnings) is not modelled.
- Competition pages list only the next ~8–10 matches, so later matches stay "Unmatched" until they appear.
- The listing page shows 1X2. The page's market dropdown (`bf-option[value="OVER_UNDER_25"]`, ...) reloads the same page with that market for every match; the scraper clicks it by value, and each choice is a separate captured "view" merged per event.
- Option elements are hidden copies and the first dropdown on the page is "Ordina per", so clicking by visible text doesn't work; the scraper dispatches the click on the option itself.
- A OneTrust cookie banner covers the page in a fresh browser.

## Fixtures

Saved in `tests/fixtures/betfair/`.
