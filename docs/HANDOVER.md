# Malavers.MapCoverage: handover

Where things stand and what's next. What we are building and why is in [PROJECT_BRIEF.md](../PROJECT_BRIEF.md);
update this file at each `/end`.

## Where it stands (7 December 2026, before Phase 0)

- **7 December: project kicked off.** Brief written by Michael. Folder set up with `CLAUDE.md`, `.gitignore`, the
  Claude Code deny rules for the identity folder (`.claude/settings.json`), `/start` and `/end` skills and this
  handover, modelled on his ClaudePace and work-hub routines. Git initialised locally on `main` with the remote set;
  personal identity confirmed. **Nothing committed or pushed yet.** The folder path in the brief was corrected to
  `C:\Code\Personal\Malavers\Malavers.MapCoverage`.

## What's next

1. **Michael** (2 min): confirm the business account is a collaborator on the GitHub repo.
2. ~~**Claude**: first commit and push~~ Done 7 December (`70659ca`, `.gitignore`, `PROJECT_BRIEF.md`, `CLAUDE.md`).
3. **Michael** (2 min): create `C:\MapCoverage-Identity\` (not in OneDrive) with an `inbox\` folder. No files yet.
4. **Claude**: Phase 0, in this order, keeping it runnable at each step:
   1. ~~`pyproject.toml`, `venv`, `ruff`, `pytest`, `config.example.toml`, README~~ Done 7 December, not committed
      (no commits until the hook and canary test exist). Also `.gitattributes` (LF) and `core/config.py`, which
      refuses an `identity_dir` inside the project or a synced folder. 5 tests pass, ruff clean.
   2. ~~`core/db.py`, migrations, `core/identity/`, boundary test and ruff rule~~ Done 7 December, not committed.
      `db/migrations/0001_initial.sql` (all section 6 tables, STRICT, basis CHECKs, non-person group labels seeded);
      `core/identity/` (normalising, random `P` + 6 IDs, aliases, unmatched names, `known_names()` for the leak
      scanner, refuses demo mode). Allow-list = pyproject TID251 per-file-ignores. 26 tests pass.
   3. ~~Synthetic fixtures with canary names; `make-demo`~~ Done 7 December, not committed. `core/demo/world.py`
      (seeded fake world: 70 maps, ~1,200 check-outs 2020 to 2026, 5 groups, leaders, former members, spelling
      variants, 3 check-in-before-check-out rows, a duplicate, typos, one pending map, 4 canary names);
      `core/demo/exports.py` writes look-alike raw exports (layout details the brief doesn't give are guesses, check
      against real `inspect` output in Phase 1); `make-demo` writes `data/demo/coverage.db` with `D` IDs, no names,
      never the real db. Once the Phase 1 importer exists, make-demo should go through it. Sunday leader rotates
      weekly in the fake world (3-person rota, one `day_leaders` row per Sunday), per Michael. 35 tests pass.
   4. ~~`check-leaks` and the git pre-commit hook~~ Done 7 December, not committed. Engine `core/leakscan.py`,
      CLI `core/check_leaks.py`, hook installed in `.git/hooks/pre-commit` (blocks data file types, scans the
      staged index). `make-demo` runs it on its output. Name normalising moved to `core/text.py`. 63 tests pass.
   5. ~~The canary end-to-end test~~ Done 7 December: `tests/test_canary.py` passes (76 tests). First-form parsers
      in `core/ingest/`, pipeline `core/ingest/pipeline.py`, log filter `core/logs.py`, stand-ins
      `core/report/pdf.py` and `core/insights.py`. Committed and pushed as `32a4bf6` through the leak hook.
   6. ~~A bare FastAPI app~~ Done 7 December: `app/main.py`, home page shows "data as of" per source (oldest wins,
      stale warning past `freshness_limit_days`), demo badge, phone-width CSS; `core/freshness.py`; `APP_MODE` env
      overrides config. No htmx yet (added when a screen needs it). 82 tests pass. **Phase 0 complete.**
5. **Michael**, before Phase 1: confirm `group_reliable_from` (brief section 14). Then provide one of each export as
   asked in brief 4a.
