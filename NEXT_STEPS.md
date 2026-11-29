# Next steps

Phases 1–3 were done on the PC on 2026-11-29 (see PLAN.md §13 and
`docs/bookmakers/`). Real scrapers: `betfair` (reference: 1X2, O/U 1.5/2.5/3.5), `sisal`, `goldbet`.
Visible browser windows for Sisal/Goldbet are fine (user decision).

Open items:

1. **Sisal blocked**: since the evening of 2026-11-29 sisal.it answers
   "Access Denied" (Akamai) to the PC, after a day of recon and test scrapes.
   Check whether it recovers before running `sisal` again; don't try to get
   around it.
2. **BTTS reference**: Betfair's market dropdown also has "Goal per entrambe
   le squadre" (`BOTH_TEAMS_TO_SCORE`); add it like the O/U lines if wanted.
3. **Demo vs real**: `smartbet scrape` with no names runs demo scrapers too
   (two reference books). Use explicit names, or change the default.
4. **Third book**: Eurobet (`docs/bookmakers/eurobet.md`) has odds JSON
   (`detail-service/.../meeting/calcio/it-serie-a`), not implemented yet.
5. **Trial**: ~2 weeks of observation (PLAN.md §12).

Stop and ask the user before anything that needs logging in or paying.
