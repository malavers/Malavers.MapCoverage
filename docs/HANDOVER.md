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
  or group figures for past campaigns. CO visits are entered in the app. 157 tests pass.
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

- **Problem rows tinted** red or yellow across the row (left bar, no wrap on dates and row numbers); stylesheet
  address carries a version so browsers never keep an old copy; yellow message border fixed. **Deckhand grid styles
  captured** (name-free, from computed styles) as `--dh-*` variables in `style.css`. Tables now use the Deckhand grid (Michael chose it);
  the count-badge and arrow colours wait for the map lists.

- **Preview crashed on Michael's database** ("no column named severity"): migration 0003 had been applied before
  columns were added to it. `core/db.py` now adds those late columns when missing (`_LATE_COLUMNS`). **Rule: new
  columns go in a new migration file, never into one that may already be applied.** 175 tests pass.

- **Michael imported real data and saved the first vault** (8 December). **"What next" panel after an import** (mock-up chosen: actions + build
  note): Save to vault, Home, fix red rows; plus a "While the app is being built" box with `BUILD_NOTE`
  (`app/main.py`) and a name-free **Copy summary for Claude**. **Claude: update `BUILD_NOTE` whenever the next build
  step changes; set it to None when the app is finished.** 175 tests pass.

- **Session summary (8 December, fourth session; last code commit `89d694a`, vault `2fa394b`, all pushed, 175 tests
  pass).** Michael asked for the import, then shaped the flow as he tested: preview then import (one card per file),
  handovers (always, same stream only) kept as notes, red/yellow problems, Downloads move-and-clear with clash
  choices, the inbox as a staging list cleared after import, a What next panel with a build note, and Deckhand's
  table style. Fixed: side by side on a differently scaled screen and after a form, a migration edited after it was
  applied. Michael fixed the red rows in Deckhand, imported real data and saved the first vault. The leak check,
  now with real names, stopped one commit on the CO's role title in the docs (not a person); docs now write "CO".
  **Untested:** the clash and clear-out flow with real downloads beyond Michael's own run; pending detection on real
  data.

- **9 December: Names to match** (decisions log; Michael chose the one-table layout and the three choices). Import
  screen card listing open unmatched names with Rows and First seen; per name: **Merge** into a known person
  (suggestions pre-selected), **Moved** (`people.moved_on`; cleared automatically when they appear on the groups page or a schedule again: moved back; never say "inactive"), **Role** (list in `core/roles.py`, only CO now), or
  Choose… for later; Hide names. Choices live in `identity.db` (identity migration 0002) and apply at the next history
  import; role rows get `assignments.checkout_role` (coverage migration 0004); the leak check skips role titles. New
  allow-listed `core/ingest/names.py`; route `POST /import/names`. `BUILD_NOTE` updated. 180 tests pass.
  **Untested on real data**; restart needed.

- **Migration slip (9 December):** identity 0002 and coverage 0004 were changed after Michael's app had already
  applied them ("no such column: p.moved_on"). Repaired on open: `_repair_early_0002` in `core/identity/` and
  `_LATE_COLUMNS`/`_GONE_COLUMNS` in `core/db.py`, both tested against the early forms. 182 tests pass. **Rule: once
  a migration file exists and Michael may have restarted the app, treat it as applied; change it only with a new one.**

- **9 December: Import page flow built** (decisions log, "Import page flow"). Sticky stage bar (1 Get exports, 2
  Preview, 3 Review, 4 Import, 5 Save to vault; done/now/waiting/skip; click jumps and outlines; on load the page goes
  to the current stage). Stage 1 has the export table (needed when, last imported, in inbox, 30-day nudge) and 1.1/1.2;
  Move to inbox runs the preview by itself (newest file of each kind); Preview inbox for files put in by hand; Tools
  row (Check files only, Campaign evaluation, Delete inbox files). Review: 3.1 Problems (red/yellow table), 3.2 Names
  to match; the preview records new unmatched names in `identity.db` and Save choices re-runs it, so choices apply to
  the same import. What next panel replaced by stage 5. Stage logic in `app/import_flow.py`. **Suggestions now come
  from close spellings only** (a shared surname pre-selected family members). 183 tests pass. Restart needed.
  **Next: a full review of the page with Michael.**

- **9 December: Import review redesign built** (decisions log, "Import review redesign"; on top of checkpoint
  `fddac5b`). Four stages: 1 Get exports, 2 Review (2.1 green What will change, with pending explained and what is
  assumed; 2.2 yellow: Accept all or Select to change, per row Accept / Keep both or Keep dates as entered / Exclude;
  2.3 red: Exclude all or Select to exclude; 2.4 Names to match with Not sure yet), 3 Import (disabled, with a list of
  what is open; `decide()` in `app/import_flow.py` checks the same on the server), 4 Save to vault. One form posts
  every decision with Import. Decisions remembered in `coverage.db` `row_decisions` (migration 0005; key
  kind|map|check-out|check-in, no names) and applied by `_history` (exclude = `needs_review`, flag `excluded`; the
  change check now compares row status too); rows decided earlier are collapsed with a count and can be changed.
  184 tests pass. Restart needed. **Untested on real data.**

- **Session summary (9 December; last commit `99247d4`, all pushed, 184 tests pass; vault last saved 8
  December).** Michael asked for unmatched-name matching, then shaped it: three choices (Merge, Moved, Role; no
  Ignore), never "inactive" (moved, with moving back), the old `active` column dropped. Testing on the real app found
  two migrations changed after being applied (repaired on open; new memory rule). He then got lost between Preview,
  Check and Import, so the Import page was redesigned twice from clickable mock-ups: numbered stages with a sticky
  bar, then a Review where every card needs a decision (colour = what happens to the rows; pill = decided), decisions
  remembered and collapsed. **Untested on real data:** the whole new Import page, name choices, row decisions,
  moving back. **The real map history has not been re-imported since the name choices.**

- **9 December, later: first real import through the new Import page** (groups, several weekly schedules, status,
  history). Michael found one problem: the stage 3 card stayed faded after every
  card was decided (the button worked; only the stage bar was updated). Fixed: `update()` in `import.html` now
  toggles `waiting` on `#stage-3`. Page review: Michael says all four stages are reasonable; he will use it for a
  while and give feedback later. History reported hundreds of rows changed and none added: most likely rows stored without a person
  before name matching existed now getting one (changed = person, role, campaign, check-in or status differs; map
  renames do not count). **Check on the next history import:** changed should be small.

- **9 December, afternoon session (all uncommitted until `/end`; 191 tests pass).** Built: service group leaders
  from the groups page tags (`[Overseer]`, `[Servant]` leads a group with no overseer, `[Assistant]`;
  `group_membership.group_role`, migration 0007); each check-out credited to the groups its person led while the
  map was held (`led_groups`, `group_credit` one/shared/non_leader/unknown, `service_day`; migration 0008,
  `_derive_group_credit`); group labels "Group: 1" / "Group: Wednesday" (migration 0006); real map-name wording
  read (`map_place`), newest import's names win; Review card **2.5 Map names to check** (possible typos with a
  proposed edit, a choice each, remembered by exact name and dropped once no longer flagged; migration 0009);
  `inspect` shows role words, map-name words and leaders per group. Michael checked the real groups page: each group
  has one leader and one assistant. `group_no` is still membership; reports use `led_groups`.
- **Design loop page** (Michael asked for more visuals): https://claude.ai/artifact/3kDfBbLXKHrKU53NUSb7kC, slug
  `163b0f76-35bf-4c63-afd3-03ac99366aa1`, source `.local/design/design-loop/index.html` (git-ignored: it quotes real figures; publish with `publish_files`,
  then the page keeps its `db` declaration). Three rounds answered and recorded (decisions log, 9 December): report
  version 1 is Michael's 25 Nov one-page summary rebuilt by the app, changed line by line, plus groups, in two views
  (with and without campaigns); reporting is like weather data; groups are a slice like map and area type.
- **Mock reports for feedback** (nothing built): `.local/design/mock-reports/mock-reports.html`, printed by headless
  Edge to `.local/print/` (a mock monthly report, 3 pages, plus a feedback page for the person who will receive it monthly; sample figures, no names).

## What's next

The plan has three parts. `/start` reads it and says what is planned; `/end` brings it up to date and copies it to
the design loop page's Build tab (the BUILD list in `.local/design/design-loop/index.html`, then republish). If
`.local/design/` is missing (other laptop), rebuild the source from the published page with `read_artifact`.

### Next session (Claude, in order)

1. **Report version 1 as an HTML page**, on the demo database first, then real data. One figures engine with a
   slice setting (map, area type, group); the line-by-line spec is in the decisions log (9 December rows).
2. **Swap dates in Review**: red back-before-out rows offer "Swap dates" beside Exclude.
3. **Group start date editable in Settings** (`group_reliable_from`, assumed 7 Dec 2025).

### Waiting on Michael

- **Mock report feedback**: print the PDF in `.local/print/`, hand it to the person who will receive the monthly report, bring back what they
  say (or type it into the design loop page).
- **Look at Review card 2.5** on the real Import page (one map name should be flagged) and say how it reads.
- **Export the rest of the weekly schedules** for the past 12 months (10 min), then import them.
- **Other laptop, when needed**: `pip install -e ".[dev]"`, start shortcut (the vault restores the data with the
  Bitwarden passphrase), then Settings (Edge profile, Deckhand address).

### Later (Claude unless marked)

- Non-leader check-outs flagged after import, and shared ones showing their groups (mock-up first).
- Monthly snapshots of the report figures, so trends build.
- Report as PDF, with the name-leak check before saving.
- Campaigns screen (suggested periods; confirm, merge, split, rename), campaign reach, CO visits screen.
- Suggestions page (ideas kept if useful, not merely interesting; mock-up first).
- Reconnect prompts when the Deckhand address or saved Edge profile stops working (mock-up first).
- Route make-demo through the real importer.
- At each phase boundary: re-evaluate whether Python is still the right language (brief section 14).
- **Michael, open:** which data may be added or edited in the app beyond CO visits and campaigns; how to mark
  weeks with merged groups; whether the map exports come from Deckhand too.
