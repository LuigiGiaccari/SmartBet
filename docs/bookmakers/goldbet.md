# Goldbet

- Site: https://www.goldbet.it/scommesse/sport
- Recon date: 2026-11-29 (from the PC, Italian IP)
- Rating: **Playwright** — clean JSON API, but plain HTTP gets 403 and the headless browser gets no API data. Works from a normal (visible) browser window.
- Needs Italian IP: yes
- Scraper: `src/smartbet/scrapers/goldbet.py` (implemented)

## Endpoints

| Purpose | Method + URL | Params / headers | Notes |
|---|---|---|---|
| Events + odds for a competition | GET `www.goldbet.it/api/sport/pregame/getOverviewEventsAams/0/1/0/{tournamentId}/0/0/0` | | Serie A `93`, Premier League `26604` |
| Single event (all markets) | not captured | | listing already has 1X2, U/O (all lines), GG/NG, DC |

## Market mapping

| Bookmaker code / name | Canonical market | Selections mapping |
|---|---|---|
| `mn` "1X2" (`spd["0"]`) | `1X2` | `1`, `X`, `2` |
| `mn` "U/O", one `spd` entry per line ("2.5") | `OU_<line>` | `U` → `UNDER`, `O` → `OVER` |
| `mn` "GG/NG" | `BTTS` | `GG` → `YES`, `NG` → `NO` |

## Quirks

- Odds are decimal (`ov`); `0.0` = not offered.
- Kickoff `ed` = `"29-11-2026 20:45"` in **Italian local time** (converted to UTC).
- Events in `leo`; event id `ei`; name `en` ("Home - Away"); competition `td`.

## Fixtures

Saved in `tests/fixtures/goldbet/` (`serie_a.json`, `premier_league.json`, trimmed).
