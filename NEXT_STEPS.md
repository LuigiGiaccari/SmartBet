# Next steps

Phases 1–3 were done on the PC on 2026-11-29 (see PLAN.md §13 and
`docs/bookmakers/`). Real scrapers: `betfair` (reference), `sisal`, `goldbet`.

Open items:

1. **Reference markets**: Betfair listing pages only carry 1X2. Capture the
   OU 2.5 / BTTS markets (single-match pages, or the "Under/Over" tab) so
   value bets on those markets have a fair price.
2. **Unattended runs**: Sisal and Goldbet refuse plain HTTP and headless
   browsers, so `fetch()` opens a visible Chromium window. Decide with the user
   whether that is acceptable for scheduled refreshes.
3. **Demo vs real**: `smartbet scrape` with no names runs demo scrapers too
   (two reference books). Use explicit names, or change the default.
4. **Third book**: Eurobet (`docs/bookmakers/eurobet.md`) has odds JSON
   (`detail-service/.../meeting/calcio/it-serie-a`), not implemented yet.
5. **Trial**: ~2 weeks of observation (PLAN.md §12).

Stop and ask the user before anything that needs logging in or paying.
