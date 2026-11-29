# Eurobet

- Site: https://www.eurobet.it/it/scommesse/
- Recon date: 2026-11-29
- Rating: **medium** — odds JSON exists; not implemented yet. Fetch method (plain HTTP vs browser) not tested.
- Needs Italian IP: yes

## Endpoints

| Purpose | Method + URL | Params / headers | Notes |
|---|---|---|---|
| Events + odds for a competition | GET `www.eurobet.it/detail-service/sport-schedule/services/meeting/calcio/it-serie-a?prematch=1&live=0` | | 88 KB, `oddGroupList` → `oddList` |

## Quirks

- Odds are integers ×100 (`oddValue: 190`), so recon's "odds-like" score was 0 — the data is there.
- `programCode`/`eventCode`/`betCode` look like the AAMS codes Sisal uses (`36481`/`687`/`3`), which could help matching.
- Also loads Sportradar widgets (stats, not odds).

## Fixtures

Raw capture in `recon/eurobet/002.json`.
