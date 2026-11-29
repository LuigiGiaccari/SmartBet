# Sisal

- Site: https://www.sisal.it/scommesse-matchpoint
- Recon date: 2026-11-29 (from the PC, Italian IP)
- Rating: **Playwright** — clean JSON API, but plain HTTP gets 403 and headless Chromium gets `ERR_HTTP2_PROTOCOL_ERROR`. Works from a normal (visible) browser window.
- Needs Italian IP: yes
- Scraper: `src/smartbet/scrapers/sisal.py` (implemented)

## Endpoints

| Purpose | Method + URL | Params / headers | Notes |
|---|---|---|---|
| Competition tree | GET `betting.sisal.it/api/lettura-palinsesto-sport/palinsesto/prematch/alberaturaPrematch` | | |
| Events + odds for a competition | GET `betting.sisal.it/api/lettura-palinsesto-sport/palinsesto/prematch/v1/schedaManifestazione/0/1-{code}?offerId=0&metaTplEnabled=true&deep=true` | | Serie A `1-209`, Premier League `1-331` |
| Single event (all markets) | not captured | | listing has 1X2, U/O lines, GG/NG, DC, Multigoal |

## Market mapping

| Bookmaker code / name | Canonical market | Selections mapping |
|---|---|---|
| `codiceScommessa` 3 "ESITO FINALE 1X2" | `1X2` | `1`, `X`, `2` |
| 7989 "U/O x.5", line = `idInfoAggiuntiva` / 100 (250 → 2.5) | `OU_<line>` | `UNDER`, `OVER` |
| 18 "GOAL/NO GOAL" | `BTTS` | `GOAL` → `YES`, `NOGOAL` → `NO` |

## Quirks

- Odds are integers ×100 (`quota: 190` = 1.90). `stato: 1` = open.
- Kickoff `data` is UTC ISO.
- Event key `codicePalinsesto-codiceAvvenimento`; market map keys `pal-avv-scommessa-info`.
- Names sometimes have double spaces (`"Lazio  - Atalanta"`).
- Snai's site has the same URL layout and loads the same `vivocha.com/a/sisal` widget, so it may share this platform (unverified).
- In one browser session, navigating to a second competition page doesn't refetch: use a fresh browser context per page.

## Blocking

On 2026-11-29, after a day of recon, debugging and test scrapes (a few dozen page loads), the Akamai CDN started answering **Access Denied** (also to a normal visible browser). Keep refreshes infrequent.

## Fixtures

Saved in `tests/fixtures/sisal/` (`serie_a.json`, `premier_league.json`, trimmed).
