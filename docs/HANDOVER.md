# Malavers.MapCoverage: handover

Where things stand and what's next. What we are building and why is in [PROJECT_BRIEF.md](../PROJECT_BRIEF.md);
update this file at each `/end`.

## Where it stands (7 December 2026, Phase 0 complete)

- **7 December: Phase 0 built, committed and pushed** (`70659ca` brief, `32a4bf6` Phase 0, `16b5ba3` web app).
  Michael asked for Phase 0 step by step and approved each commit. 82 tests pass, ruff clean, pre-commit leak hook
  installed in `.git/hooks/pre-commit`. What exists:
  - `core/config.py` (refuses an identity folder inside the project or a synced folder; `APP_MODE` env overrides).
  - `coverage.db` schema (`db/migrations/0001_initial.sql`) and `core/db.py`; `core/identity/` is the only code that
    opens `identity.db`; random `P` + 6 IDs. Allow-list for importing it = pyproject TID251 per-file-ignores
    (`core/identity/**`, `core/check_leaks.py`, `core/ingest/pipeline.py`, two tests), enforced by ruff and
    `tests/test_boundary.py`.
  - `check-leaks` (engine `core/leakscan.py`, CLI `core/check_leaks.py`) and the hook (blocks data file types, scans
    the staged index). Without an `identity.db` it checks no names and says so.
  - Synthetic world and look-alike exports (`core/demo/`), `make-demo` -> `data/demo/coverage.db`.
  - First-form parsers (`core/ingest/`), pipeline into an empty `coverage.db`, log name filter (`core/logs.py`),
    report and insight-pack stand-ins. **The canary test passes.**
  - Bare app (`app/main.py`): home page with data as of per source, demo badge, phone width.
- **Decided this session** (all in the brief's decisions log): Sunday has a leader that rotates weekly, stored per
  Sunday, not carried forward; ID format; allow-list approach; leak-scan matching rules; Python 3.13 floor.
- **Untested against real files:** every parser layout detail the brief doesn't give (title rows, groups page markup,
  schedule sheet name, map-name wording, how `Assigned` and `In`/`Out` look). Phase 1 starts by checking them.
- **Raw exports found in `.local/inbox/`** at `/end` (11 weekly schedules, November 2026 to February 2027, and a
  map history). Not opened. They contain names and must move to the identity inbox. The run of weekly schedules
  looks like the source for past Sunday leaders (brief section 14). Weekly schedules can be assumed available for
  the past 12 months (decisions log).

## What's next

1. **Michael** (2 min): move the 12 files from `.local\inbox\` to `C:\MapCoverage-Identity\inbox\` (create it,
   outside OneDrive, if it doesn't exist), then delete them from `.local\inbox\`. Raw exports never go in the project.
2. **Michael** (5 min): add the latest map status export (`Maps_Export.xlsx`) and the saved groups page to the
   identity inbox, so there is one of each source (brief 4a, Phase 1).
3. **Michael** (1 min): confirm the date the current groups started (`group_reliable_from`, default 2025-12-07).
4. **Michael** (2 min): confirm the business account is a collaborator on the GitHub repo.
5. **Claude**: Phase 1 step 1, the name-free `inspect` command (`python -m core.inspect <file>`): sheet names,
   headings, types, row counts, date range, masked samples. Michael runs it on each file and pastes the output.
6. **Claude**: adjust the parsers to the real layouts (stop and ask where they differ from the brief), then
   diff-based re-import, data checks, pending detection, a schedule import that takes many weekly files, and the
   Import screen. Route make-demo through the real importer.
