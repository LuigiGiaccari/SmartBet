# Next steps (instructions for Claude running on the PC)

Read PLAN.md and README.md first. Phases 0 and 4–6 are done and use demo
scrapers. Do Phases 1–3 now, from this PC (it has an Italian IP, which the
bookmaker sites require).

1. **Setup**: create `.venv`, `pip install -e ".[dev,browser]"`,
   `playwright install chromium`, run `pytest` (55 tests should pass).
2. **Recon**: run `python scripts/recon.py <book>` for `sisal`, `snai`,
   `eurobet`, `goldbet` and `pinnacle`. A browser window opens: navigate it to
   Calcio → Serie A, one single match, and Premier League (use Playwright or ask
   the user to click if needed). Don't log in anywhere. If a site fails to load
   or shows few odds-like values, note it and move on.
3. **Assess**: read each `recon/<book>/index.md`, rate each book easy / medium /
   Playwright-needed / skip, and write `docs/bookmakers/<book>.md` from
   `TEMPLATE.md`.
4. **Scrapers**: implement real scrapers for Pinnacle (reference,
   `is_reference = True`) and the 2 easiest Italian books in
   `src/smartbet/scrapers/`, following `base.py`: a pure `parse()` tested
   against saved responses in `tests/fixtures/<book>/`, and `fetch()` using
   `PoliteClient`. Map markets to `1X2`, `OU_2.5` and `BTTS`. Register them in
   `scrapers/__init__.py`.
5. **Check**: run `smartbet scrape` with the real scrapers and look at matching
   and opportunities in `smartbet dashboard`. Fix team-name matching issues.
6. **Save**: commit on `main` and push. Update the progress list in PLAN.md §13.

Stop and ask the user before anything that needs logging in or paying.
