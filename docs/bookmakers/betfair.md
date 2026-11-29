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
| `OVER_UNDER_25` | `OU_2.5` | not on the listing page — TODO |
| `BOTH_TEAMS_TO_SCORE` | `BTTS` | not on the listing page — TODO |

## Quirks

- Exchange prices: we take the best **back** price; overround ~1–3%. Commission (~5% on winnings) is not modelled.
- Competition pages list only the next ~8–10 matches, so later matches stay "Unmatched" until they appear.
- Only 1X2 on listing pages: OU/BTTS value bets currently have no reference price.

## Fixtures

Saved in `tests/fixtures/betfair/`.
