# <Bookmaker name>

- Site: https://...
- Recon date:
- Rating: easy (plain JSON) / medium (tokens, cookies) / Playwright / skip
- Needs Italian IP: yes/no

## Endpoints

| Purpose | Method + URL | Params / headers | Notes |
|---|---|---|---|
| Competition list | | | |
| Events + odds for a competition | | | |
| Single event (all markets) | | | |

## Market mapping

| Bookmaker code / name | Canonical market | Selections mapping |
|---|---|---|
| | `1X2` | `1`, `X`, `2` |
| | `OU_2.5` | `UNDER`, `OVER` |
| | `BTTS` | `YES`, `NO` |

## Quirks

- Odds format (decimal? multiplied by 100?)
- Time zone of kickoff times
- Pagination / rate limits

## Fixtures

Saved in `tests/fixtures/<bookmaker>/`.
