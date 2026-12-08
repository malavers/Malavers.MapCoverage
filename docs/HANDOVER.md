# Malavers.MapCoverage: handover

Where things stand and what's next. What we are building and why is in [PROJECT_BRIEF.md](../PROJECT_BRIEF.md);
update this file at each `/end`.

## Where it stands (7 December 2026, Phase 1 started: tools ready, no real data imported yet)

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
  map history). Not opened. The run of weekly schedules looks like the source for past Sunday leaders; weekly
  schedules can be assumed available for the past 12 months (decisions log).
- **7 December, after `/end`: private folder and vault decided** (decisions log). Michael wants to navigate from the
  repo folder down on either laptop, drop exports in one place and have them consumed then deleted, and keep the
  passphrase in Bitwarden with the app prompting for it. Done now: config uses one `private_dir` (default `private/`:
  `inbox/`, `identity/identity.db`, `coverage.db`); demo db moved to `data/demo/`; identity check allows only the
  project's `private/`; `.gitignore` ignores `private/` and all of `vault/` except `*.vault`; the hook blocks
  `private/` and (until the vault exists) `vault/`; Claude Code deny rules cover `private/` (note: they also block any
  shell command whose text mentions `private/`, so edit docs with the editor); `CLAUDE.md`, `/start`, `/end`, brief
  and README updated. 86 tests pass. **Not built yet:** vault save/open, start shortcut, import-then-delete.

- **7 December, later session: vault built** (decisions log, two rows). `core/vault.py` (scrypt + AES-256-GCM, plain
  authenticated header with no names, `vault-state.json` for status, conflicts refused unless ticked, replaced data
  kept in `private/previous/`), `core/vault_git.py` (commit and push only the vault file, personal identity only),
  `vault` CLI, hook lets `vault/mapcoverage.vault` through only after an encryption check, app home banner + `/vault`
  page (mock-up approved), `Start Map Coverage.cmd` + VS Code task (pull, start on 127.0.0.1, open browser).
  `core/vault.py` and its test joined the identity allow-list (Michael chose this over moving it into
  `core/identity/`). New dependencies: `cryptography`, `python-multipart` (run `pip install -e ".[dev]"` on the other
  laptop). 109 tests pass. **Not yet tried with real data**: no vault file exists until Michael's first save.
- **Bitwarden hook-up** (decisions log): the Bitwarden browser extension fills the Vault page's passphrase; item
  username `Map Coverage vault`, website `http://127.0.0.1:8000`. 110 tests pass.

- **Phase 1 started: `inspect` built** (`core/inspector.py`, command `inspect`; decisions log). Tested on the
  synthetic exports and on hostile layouts (names in title rows, extra columns, a different groups page): no name or
  name word appears in the output. No unmatched-name count (would need `identity.db`). 118 tests pass.
- **Import screen, first part** (mock-up approved): `/import` with Open folder (creates the inbox if missing),
  the waiting files, Check files (runs inspect) and Copy. `inspect` also creates a missing inbox. 121 tests pass.
- **UI redesign** (Michael chose sidebar + cards): dark sidebar with Home, Import, Vault and greyed "coming later"
  sections; Home dashboard (next-step card, data as of, vault card); Import as numbered steps; Vault with status pill
  and how-it-works. App icon (`tools/make_icon.py`) on the desktop shortcut and browser tab. Checked in headless Edge
  at desktop and phone widths on synthetic data. **Clarified with Michael:** the app does the routine data work; the
  check result goes to Claude only while the importer is being fitted to the real files (no "Send to Claude" button).
- **Downloads pick-up, Settings, Open Deckhand** (decisions log, two rows): Deckhand's terms rule out scraping and
  sharing the login. Settings picks the Edge profile (Michael uses Profile 9) and Deckhand address; the pick-up lists
  only exports from that site whose content matches, and moves only what is ticked. Groups pages saved with Ctrl+S
  may show "source unknown" (unconfirmed until a real save). 138 tests pass.
- **Session summary (7 December, third session; last commit `2a97f5b`, all pushed, 138 tests pass).** Built: vault,
  Bitwarden fill, `inspect`, Import screen, sidebar redesign, icon and desktop shortcut ("Map Coverage", made on this
  laptop only), README "Day to day" section with .NET equivalents, Settings, Open Deckhand, Downloads pick-up.
  **Untested on real data or the real Edge profile:** Open Deckhand, the pick-up's source check on a real Deckhand
  download (a groups page saved with Ctrl+S may show "source unknown"), the start shortcut's pull, the vault.
  **On hold:** Deckhand-style theme (options: teal sidebar and flat; navy with teal accents; leave as is). Michael asked
  to wait until he comments. Only Deckhand's public login page could be seen (flat teal `#0080AB`, light headings).

- **Open Deckhand confirmed working by Michael.** Added **side by side** (decisions log): Deckhand opens in its own
  window and both windows are sized to halves of the screen; Settings has the tick box and app side. Geometry is
  tested, and **Michael confirmed it works** on his real setup. 141 tests pass.

- **8 December: Deckhand-style theme and one-click Close** (decisions log, two rows). Teal top bar replaces the
  sidebar, using Deckhand's own colours and font weights (captured name-free from its computed styles). **Close**
  (top bar, right) closes the app's and Deckhand's Edge windows and stops the app, asking first if the vault has
  unsaved changes. The start shortcut opens the app in its own Edge window in the Settings profile; its console
  pauses only on errors. **Michael confirmed** Close and the profile work on his setup. 148 tests pass.

- **8 December, later: first real exports checked; history problems; campaign evaluation** (decisions log, nine rows
  of this date). Michael ran **Check files** on the real exports (map history, map status, weekly schedules, groups
  page). Parsers fitted: schedule dates in words, status footer in the Map Type column, groups labels in spans; all
  four kinds now parse, and the synthetic exports copy the real layouts. **History problems** (`history_checks.py`):
  listed name-free on the Import screen and in `inspect`; the import warns but runs (Michael chose warn); stored per
  load (migration 0002), Home shows a warning. Michael found the first overlaps were campaign lending, so regular and
  campaign check-outs are now checked as separate streams. **Campaigns:** `explore-campaigns` (and an Import button,
  Campaign evaluation) evaluated them name-free on the real history. Decided: two values for coverage (without and
  with campaigns), per-map campaign reach, maps missed by recent campaigns, campaigns stored as records with three
  shapes (month, weeks, to an event) that the app suggests from the data and Michael confirms; no durations, no people
  or group figures for past campaigns. Circuit overseer visits are entered in the app. 157 tests pass.
  **Untested:** the second-stream overlap rule and the Home warning on real data (no real import yet). Michael is
  correcting flagged history entries in Deckhand.

- **8 December, fourth session: the import is built** (decisions log, "How the import works"). `core/ingest/pipeline.py`
  now has `find_exports` (sorts the inbox by content), `preview_import` (runs everything in a transaction, rolls
  back, writes nothing) and `apply_import` (commits, records unmatched names with per-import counts, deletes the
  imported files). Migration 0003: `map_status` (latest status snapshot), `schedule_days` (every schedule day seen;
  `day_leaders` rebuilt from them), view `pending_from_status`. Group fields are derived with SQL from the
  membership rows. Import screen step 3 (mock-up chosen: one card per file): Preview import, then Import or Cancel;
  refuses if the inbox changed since the preview. The Phase 0 `import_exports` stays as a wrapper for the canary
  test. 167 tests pass. **Not tried on real files yet.** Restart needed (new routes).
- **Side by side on the laptop screen** (Michael: worked on the main screen, not after moving the app to the laptop
  screen). Likely cause: different display scaling. The layout thread is now per-monitor DPI aware and places each
  window twice (Edge resizes a window that changes monitor). **Michael to confirm** on the laptop screen.
- **Handovers** (decisions log): a same-day check-in and next check-out by a different person (same map and stream)
  is a handover, not a return. `find_handovers` marks `assignments.handover`; the overlap fix text suggests the
  correction when the person changes; the preview shows the count. **Coverage metrics (not built yet) must join a
  handover row with the next one** and count one working. Each handover is also kept as a map note in
  `annotations` (Michael: notes, not reporting data); the Notes screen should list them. 170 tests pass.

- **Downloads list tidy-up** (Michael chose "newest ticked + delete"): only the newest file of each kind is ticked to
  start with (every weekly schedule is), older ones show an "older" tag, **Delete ticked** sends files to the Recycle
  Bin (same safety as the move: only recognised exports, never another site's), and a Refresh button sits by the
  list. Side by side on the laptop screen: **confirmed fixed** by Michael. 172 tests pass.

- **Downloads, inbox and import flow reworked** (decisions log, "Downloads to inbox to import"). Downloads: Move
  ticked, delete the rest (confirm step lists the rest and any name clash: replace or keep both). Inbox: a list with
  tick boxes (newest per kind pre-ticked), buttons Preview import of ticked, Check ticked, Delete ticked, Campaign
  evaluation. After an import the inbox is cleared (used files deleted, others to the Recycle Bin). Recycle Bin via
  `pickup._recycle` (tests replace it so the real bin is not touched). 173 tests pass. Restart needed.

- **Problems split red and yellow** (decisions log). Red rows are stored as `needs_review` and left out of numbers;
  yellow rows are used with an assumption (overlap by someone else = handover on the next check-out date; duplicate
  copy ignored). Check, preview, inspect and Home show the split; Home warns about red only. **Reports and metrics
  (not built yet) must leave out `needs_review` rows.** 174 tests pass.

- **Open Deckhand after a form** (Michael: Deckhand stayed full screen, app showed a black page). Cause: the return
  page was a form-only address (`/import/check`), giving a 405 page with no "Map Coverage" title, so the layout could
  not find the app window. Now it returns to the section page. Problem map numbers: plain text, no pill dot, no wrap.
  **Michael to confirm** side by side after Check ticked. 174 tests pass.

## What's next

1. **Michael** (15 min): finish correcting the flagged history entries in Deckhand, re-export the map history into
   the inbox, **Check files**, and paste the "history problems" section. Also confirm the group sizes the check shows
   match the real groups, and say what the third role tag on the groups page is (it was masked).
2. **Michael** (10 min): export the weekly schedules for the past 12 months (only one past week is in the inbox so
   far; they give past Sunday leaders).
3. **Michael**, once the corrected history is ready: restart the app, put all four exports (and any extra weekly
   schedules) in the inbox, **Preview import**, check the counts look right, then **Import**. Then **Save to vault**.
   Paste the preview's counts if anything looks off (they are name-free).
3a. **Claude**, rest of the import: unmatched names on the Import screen (alias to a person, former/other, ignore;
   mock-up first), map-name typo cleaning, `service_day` derivation (brief section 5), route make-demo through the
   real importer. Restart needed after app changes: say so each time.
4. **Claude**, after the import: campaigns screen (suggestions from the 14-day grouping snapped to a month or whole
   weeks; confirm, merge, split, rename, delete, add; three shapes), "check the Campaign tick" history problem, two
   values for coverage, per-map campaign reach, maps missed by recent campaigns. Circuit overseer visits screen.
   Ask for a mock-up choice before each screen.
5. **Michael** (2 min): create the Bitwarden item: username `Map Coverage vault`, website `http://127.0.0.1:8000`,
   a generated passphrase of 12+ characters (needed for the first vault save).
6. **Michael** (1 min each): confirm the date the current groups started (`group_reliable_from`, default
   2025-12-07); confirm the business account is a collaborator on the GitHub repo; say whether the map exports come
   from Deckhand too.
7. **Claude** (Michael's notes, 7 December): **reconnect prompts** when the Deckhand address or the saved Edge
   profile no longer works; mock-up choice before building.
8. **Claude**, at each phase boundary: **re-evaluate whether Python is still the right language** (brief section 14).
9. **Open, Michael to decide later:** which data may be added or edited in the app beyond circuit overseer visits and
   campaigns; how to mark weeks with merged groups or all groups combined.
10. **Michael**, once real data is imported: **Save to vault**; on the other laptop `pip install -e ".[dev]"` (new
   command `explore-campaigns`), then the start shortcut and Settings there.
