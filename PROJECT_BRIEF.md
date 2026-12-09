# Map Coverage Tool: Project Brief

Project name: **Malavers.MapCoverage**. Project folder: `C:\Code\Personal\Malavers\Malavers.MapCoverage`.
Real data lives in the git-ignored `private/` folder inside the project and travels between laptops only in the
encrypted `vault/mapcoverage.vault` (section 2a, decisions log 2026-12-07).
Git remote: `https://github.com/malavers/Malavers.MapCoverage.git`. **The repository must stay private.** The first commit is only `.gitignore`, `PROJECT_BRIEF.md` and `CLAUDE.md`; install the pre-commit leak scan (section 2a) before any other commit.

Written 7 Dec 2026. This is the single source of truth for what we are building and why.
Read it fully before writing any code. If something here is unclear or conflicts with what you
find in the data, **ask before guessing** and record the answer in the "Decisions log" at the end.

---

## 1. Purpose

A small, local tool that **supports** the existing territory assignment app. It does not replace it
and never writes back to it. It does three jobs:

1. **Quick answers.** Answer questions about map coverage quickly, for the coordinator or for others who ask.
2. **What to assign.** When a group leader asks for a map, suggest a short list with plain-language reasons,
   so coverage stays even and groups get good variety.
3. **Monthly report.** Produce the same-shaped monthly PDF every month for the report recipient
   (a role the user calls the "Service Overseer"; the holder can change, so it is configured as a role).

It is about **coverage, timespans and frequency**, including comparison between groups, so the work
can be balanced. It is **not** a tool for measuring individuals. All the work is voluntary.

The user is the coordinator who assigns maps. A second person also assigns maps.

## 2. Principles (these override convenience)

1. **Names stay local, are structurally separated, and never appear in outputs.** The local app may store and
   show publisher names (they are needed to link the data), but they live **only in a separate identity file outside
   the project folder** (section 2a). `coverage.db`, the project folder, reports, PDFs, emails, exports for others and
   anything sent to an AI must never contain a name. Reports use group labels (section 11). Remote means sensitive:
   if the tool ever runs on a remote system, the identity file is the only thing that needs strong protection.
2. **Never present an assumption as a fact.** Anything inferred (group at the time, distance band,
   service day, lead days) carries a visible basis label: `confirmed`, `assumed`, or `unknown`.
   Reports and screens show these labels.
3. **Numbers come from code, not from AI.** AI only explains, drafts wording and asks questions.
   Every figure in a report must be reproducible from SQL.
4. **Human reasons are authoritative.** The user can attach a reason to any anomaly or trend.
   Reasons are never overwritten by AI and are reused as context later (see section 9).
5. **Trends must respect data limits.** Group data only covers roughly the last 12 months
   (section 5). Older data is used for map-level trends only.
6. **Plain wording, uncluttered layout.** Short descriptions, one line of definition under every figure.
7. **Support, not replace.** Read-only with respect to the assignment app. The only thing the tool
   records itself is a small *pending* list and the user's notes.

## 2a. Leak protection (built in from Phase 0, before any real data is loaded)

Scenario to defend against: a database or file gets dropped somewhere to demo or test, and it still contains
publisher names. Name text alone is not personal data, but if it is exposed it could raise questions. The defence is
structural, so it does not rely on remembering to scrub anything.

1. **Two files, one private folder.** All real data lives in `private/` inside the project (set by `private_dir` in
   `config.toml`). It is git-ignored, blocked by the pre-commit hook and denied to Claude Code, and never in a
   cloud-synced folder (OneDrive, Dropbox, iCloud).
   - `private/inbox/`: drop new raw exports here. They are **consumed and deleted**: once an import is confirmed, the
     files are removed; nothing raw is retained.
   - `private/identity/identity.db`: names, aliases and unmatched names; the only file mapping names to keys.
   - `private/coverage.db`: it can **never** contain a name, not even briefly.
   - **Moving between laptops:** both databases travel together, only inside `vault/mapcoverage.vault`, encrypted with a
     passphrase kept in Michael's Bitwarden. The app asks for it when it needs it: on start-up when the vault is newer
     than the local data, and when saving changes for the other laptop ("Save to vault"). The passphrase is never
     written to disk. One laptop at a time: the databases cannot merge, so the last saved vault wins. "Save to vault"
     also commits and pushes the vault file (only that file, personal identity only); the start shortcut pulls first.
     When both sides changed, the app refuses until told to go ahead, and keeps the replaced data in
     `private/previous/`. Hosting later gets the vault plus the passphrase as a secret.
   - Why not scrub a copy instead: deleting names from a SQLite file does not reliably remove them (old pages, `-wal`
     and journal files can keep the text). A file that never held a name cannot leak one.
2. **One boundary in code.** Parsers read the raw files and return rows that contain names. Only `core/identity/`
   may open `identity.db`. It swaps each name for an opaque `publisher_id` **before** anything is written to
   `coverage.db`. Nothing else imports it (enforced by a test and a lint rule).
3. **IDs are random, not derived from the name.** Never hash a name to make an ID; a hash can be reversed by trying
   a list of names.
4. **Reports and the insight pack open `coverage.db` only.** The report process is given only that path.
   Only the Groups and Import routes of the web app also open `identity.db`.
5. **Free text is the main leak path** (notes, reasons, import warnings, error messages). Notes warn when they contain a
   known name. Logging and exception output must not include row values; a log filter redacts known names.
6. **Leak scanner (`check-leaks` command).** Scans a file or folder for every known full name and alias: SQLite text
   columns and raw bytes, PDFs, CSV/XLSX, HTML, logs. Runs automatically:
   - before any PDF or export is saved (see the name-leak check in section 11),
   - before a demo export is produced,
   - as a git pre-commit hook.
7. **Demo and test data.** `make-demo` builds a fresh `coverage.db` from **synthetic data by default** (fake maps
   activity, fake IDs, fake labels). A "scrubbed real" mode may be added later but is never the default: even without
   names, real territory activity is still real. Tests use synthetic data only.
8. **Canary names.** The test fixtures contain invented, unmistakable names (for example "Zzyzx Testperson"). One test
   runs the full import and report path and asserts the canary text appears in **no** file except the fixture inbox and
   `identity.db`: not in `coverage.db` (bytes and tables), reports, logs or the insight pack.
9. **Masked screens.** Names are masked by default (shown as `P0012`); a toggle reveals them on the Groups and Import
   screens. This protects against screenshots and screen sharing. `APP_MODE=demo` refuses to open `identity.db`.
10. **Git and AI hygiene.** `.gitignore` excludes `private/`, `data/`, `*.db`, `*.xlsx`, `*.html` inbox files and
    everything in `vault/` except the `.vault` file. The pre-commit hook blocks `private/` and data file types, scans
    staged files, and lets the vault file through only once it checks it is encrypted. Claude Code is denied
    `private/` by its settings, and the `/start` and `/end` routines never open, list or search it. (Trade-off accepted
    by Michael: with `private/` inside the project, keeping Claude Code out relies on these rules rather than distance;
    raw exports are deleted soon after import, so `identity.db` is the only plain file with names.)

## 2b. Git and the repository

- Remote: `https://github.com/malavers/Malavers.MapCoverage.git`. **The repository must stay private.** Only the
  `malavers` account has access (no collaborators; Michael, 8 December 2026). Do not add collaborators.
- **First commit contains only `.gitignore`, `PROJECT_BRIEF.md` and `CLAUDE.md`.** No other file is committed until
  the pre-commit leak scan (section 2a) is installed and the canary test passes.
- Connect the folder (from `C:\Code\Personal\Malavers\Malavers.MapCoverage`). The `malavers@` in the URL makes Git
  Credential Manager use the personal login; the commit identity comes from `~/.gitconfig-personal` (never set
  `user.name` or `user.email` in this repo, never use `gh`: it is signed in to the work account):
  ```
  git init -b main
  git remote add origin https://malavers@github.com/malavers/Malavers.MapCoverage.git
  git add .gitignore PROJECT_BRIEF.md CLAUDE.md
  git commit -m "Add project brief"
  git push -u origin main
  ```
- **Always add files by explicit path.** Never `git add .` or `git add -A`. Never use `--no-verify`. Never force-push
  without asking the user.
- **Git history is permanent.** A name committed once can be recovered from history even after the file is deleted.
  If a name is ever committed or pushed, stop and tell the user at once. Do **not** just delete it in a new commit;
  the history has to be rewritten (or the repo recreated) and the user decides how.
- Commits carry the author name and email from the user's Git config. That is acceptable for a private repo; make the
  user aware of it before the repo is ever made public.
- Commit at the end of each phase, with a short plain message (no data values, no names).

## 3. Recommended framework

Chosen for: runs locally from VS Code, easy to set up, one codebase that can later be hosted and used
from an iPhone home-screen app without a rewrite.

| Area | Choice | Why |
|---|---|---|
| Language | Python 3.12+ in a virtual environment (`uv` or `venv`) | Best fit for data work and reports |
| Web app | **FastAPI + Jinja2 templates + htmx** | Server-rendered pages, no JS build step, works on a phone-sized screen from day one |
| Database | **SQLite**: shareable `coverage.db` (no names, ever) and a separate `identity.db` (names), both in git-ignored `private/`, plain SQL files and SQL views | Zero setup; same tables can move to Postgres/Supabase later |
| Reading files | `pandas` + `openpyxl` (xlsx), `beautifulsoup4` + `lxml` (HTML) | |
| Charts / PDF | `matplotlib` + **ReportLab** | Pure Python PDF, no extra Windows installs (WeasyPrint is a possible later swap) |
| Tests / lint | `pytest`, `ruff` | |
| Config | `config.toml` (non-secret), `.env` (secrets), both git-ignored | |
| Run | `uvicorn app.main:app --reload`, open `http://localhost:8000` | Also reachable from the iPhone on home Wi-Fi to try the layout |

Target machine is a Windows laptop. Avoid anything that needs a compiler or system libraries.

### Suggested layout

```
Malavers.MapCoverage/
  PROJECT_BRIEF.md        # this file
  CLAUDE.md               # one line: "Read PROJECT_BRIEF.md first."
  README.md               # how to set up and run
  pyproject.toml
  config.example.toml
  app/                    # FastAPI routes, templates, static files
  core/
    ingest/               # history.py, status.py, schedule.py, groups_html.py
    pseudonymise.py
    db.py
    metrics/              # SQL views + small Python helpers
    ranking.py            # "what to assign" shortlist
    insights.py           # anomaly rules + insight pack
    report/               # pdf.py, later email.py
  db/migrations/          # numbered .sql files
  core/identity/          # the ONLY code allowed to open identity.db
  vault/mapcoverage.vault # COMMITTED, ENCRYPTED: identity.db + coverage.db for moving between laptops
  private/                # GIT-IGNORED, never leaves the laptop, denied to Claude Code:
    inbox/                #   drop raw exports here; deleted once imported
    identity/identity.db  #   names, aliases, unmatched names
    coverage.db           #   working data, no names
  data/demo/              # GIT-IGNORED: synthetic demo coverage.db from make-demo
  tests/                  # uses SYNTHETIC sample data only
```

## 4. Data sources

All are exported by the user from existing tools. None is edited in place.
Real files contain names: they go in `private/inbox/`, are deleted once imported, and are never committed.

| Source | Format | What it is | Notes |
|---|---|---|---|
| **Map history** | `.xlsx`, sheet `Map-History` (header on row 2) | One row per check-out: `Number, Name, Publisher, Check-out, Check-in, Campaign` | Dates are `d/m/yyyy` text. About 1,146 rows, 68 maps, Jan 2020 to Dec 2026. The `S-13` sheet is a print grid: **ignore it** |
| **Map status** | `.xlsx`, sheet `Maps` (title row, header on row 2, footer row "Report Generated: ...") | Current snapshot, one row per map: `Map No., Map Type, Map Name, Count, In, Out, Assigned, CheckOut, CheckIn` | Truth for "what is out now". 70 rows: 68 real maps plus `01` (combined phone/letters map) and `R00` (rural overview), which are excluded from coverage. `Out = X` means currently out; its CheckIn is the *previous* return |
| **Weekly schedule** | `.xlsx` | `Day, Date, Time, Description, Conductor` for one week (Mon to Fri and Sun, no Saturday row) | See leader carry-forward rule below |
| **Saturday groups** | Saved `.html` page (Deckhand Publisher "Groups" screen) | Group 1 to 5, each a list of people (29 to 35 each; 160 total, each in exactly one group) | Contains role tags such as `[Servant]`; **ignore the tags**, they are not needed. Parse group headings `Group N` then the names under them |

### Import rules

- Every import writes a `data_loads` row (`source_type`, `source_file`, `data_as_of`, `loaded_at`, row counts).
  **Every screen and report shows "data as of ..."** so two coordinators can judge freshness.
- **Idempotent and diff-based.** Re-importing the same file changes nothing. Importing a newer file shows
  *what changed* (new assignments, returns, group moves, new unmatched names) before the user confirms.
- **Pending detection.** If the status file shows a check-out newer than the history for a map, that map was
  assigned after the history download. Show it as pending automatically.
- **Weekday leaders carry forward.** A weekday leader stays the same until changed. A schedule import records a row
  in `day_leaders` only when the leader for that weekday differs from the current one (set `valid_from` to the
  date in the file, close the previous row). A weekday with no leader for a period is allowed.
- **Sunday rotates weekly.** Sunday's leader is a small rota taking turns, so it does **not** carry forward: each
  Sunday whose leader is known gets its own `day_leaders` row (`valid_from` = `valid_to` = that Sunday). A Sunday with
  no record has leader `unknown`; never fill it from the previous week.
- **Group snapshots.** Each groups import is compared with the previous snapshot. Changes are stored as dated
  membership rows from the import date. See section 5 for how far back this can be trusted.
- **Name matching.** Names are normalised (case, accents, punctuation, e.g. two spellings of one surname) and mapped to a
  `publisher_id` through the `people` and `aliases` tables in `identity.db` (inside `core/identity/` only). Unmatched names are listed on the Import screen for the user
  to resolve (alias, "former/other", or ignore). Current match rate: 39 of 59 history publishers are in the group
  list (77% of rows; 85% of 2026 rows). Unmatched names are probably former members, visitors, role labels or
  spelling differences, so do not drop their rows.
- **Cleaning at load.** Fix obvious typos in map names ("Miggle Ridge", "Maplewoopd"). Parse map names
  into `locality_type` (City, SemiRural, Township, Rural) and `place` (Drayton, Wyreema, Cambooya, ...).
- **Data checks** (reported, not silently fixed): check-in before check-out (8 rows today), blank check-in on a map
  that is not currently out, a map out much longer than normal, duplicate rows, status vs history mismatches.
  Blank check-ins are mostly maps currently out (24 today), not lost returns.

## 4a. Asking the user for files (data requests)

The user downloads fresh exports as needed and will provide any file on request. The AI assistant **asks for files;
it does not go looking for them and does not open the raw files itself** (they contain names).

**How a request works**

1. **Ask clearly.** Say which file, why it is needed now, how fresh it needs to be, and where to save it. For example:
   "I need a fresh map history export to test the import. Please download it and save it in
   `private\inbox\`, then run `inspect` and paste the output here."
2. **The user saves the file in `private/inbox/`** (see section 2a). The file name can stay
   as downloaded; the importer reads the date from the content or file name and records `data_as_of`.
3. **The user runs the tool's `inspect` command and pastes its output.** `inspect` prints a name-free summary only:
   sheet or section names, column headings and types, row counts, date range, count of unmatched names, data-check
   results, and a few sample rows with every name masked (`P0012`, `Name-A`). It never prints a real name.
4. **If the file does not look like the brief describes** (headings moved, new columns, a different date format),
   stop and ask before adapting the parser. Record the answer in the decisions log.
5. **Never ask the user to paste raw file contents** into chat. Ask for `inspect` output, headings or counts.

**Which files, and when**

| File | Needed for | Refresh | Notes |
|---|---|---|---|
| Map history (`.xlsx`, sheet `Map-History`) | Every import, quick answers, trends | Before assigning when possible; at least before each monthly report | The `S-13` sheet is ignored |
| Map status (`Maps_Export.xlsx`, sheet `Maps`) | What is out now, pending detection, map list | Same time as the history | Compare its generated time with the history |
| Weekly schedule (`.xlsx`) | Weekday leaders (carry forward) | When a leader changes; check at least monthly | One row per weekday for one week |
| Saturday groups (saved `.html` page) | Group 1 to N membership | When groups change; check before each monthly report | No Excel export exists. Dates start from the import |
| A fresh set of all four | Before building each monthly report | Monthly | Ask for all four together so the data is consistent |

**Ask for the right file at the right time**
- Phase 1 (import): one of each file, to build and test the parsers.
- Phase 3 (groups, week): a fresh groups page and schedule.
- Phase 4 (what to assign): fresh history and status together, so "currently out" is accurate.
- Phase 6 (monthly report): a fresh set of all four.
- Whenever a screen or report would show data older than the configured freshness limit, say so and ask for a fresh set.

## 5. Groups: two layers, and the 12-month limit

**Layer 1: Group 1 to 5** (the HTML export). These are the Saturday groups. A person's group is the comparison
group for coverage trends. The number of Saturday groups can increase or decrease over time, so `group_no` is
open-ended.

**Layer 2: Service day.** Mon to Fri and Sun (from the schedule, with that day's leader) and Saturday. This is
the day a map is meant to be worked.

Important caveats:

- The person who checks a map out is **not always the group leader**, and on Saturday the weekend leader is not
  always the person coordinating the map work. The aim is to align these better over time. So a group on an
  assignment means "the publisher who checked it out belongs to this group", always labelled soft.
- **Group data is only reliable for about the last 12 months at most.** Config value `group_reliable_from`
  (default `2025-12-07`; the user will confirm the real date the current groups started, which may be later).
  - Rows **on or after** it: group is `assumed` (current snapshot, or `confirmed` once snapshots exist for that date).
  - Rows **before** it: `group_no` is `NULL`, basis `unknown`. They are used in **map-level and area-level trends
    only**, never in group comparisons. Do not back-apply today's groups to older history.
- A publisher can be a weekday leader and also in a numbered group. `service_day` is derived as: if the publisher
  led a weekday on the check-out date, that day; else if in a numbered group, Saturday; else `unknown`.
  Basis is `assumed` unless unambiguous.
- Later (not v1): optional `saturday_leaders(date, group_no, publisher_id)` so we can measure how often the
  check-out is made by that day's actual leader.

## 6. Data model (draft headings)

### `coverage.db` (shareable; contains no names, ever)

| Table | Columns |
|---|---|
| `maps` | `map_number` (PK), `map_type`, `locality_type`, `place`, `map_name`, `distance_band`, `distance_band_source`, `in_coverage` (false for 01 and R00), `hold_flag`, `hold_reason` |
| `publishers` | `publisher_id` (PK), `first_seen`, `last_seen` |
| `assignments` | `assignment_id`, `map_number`, `publisher_id`, `check_out`, `check_in`, `days_out`, `status` (returned / out / needs_review), `campaign_flag` (as exported; no campaign periods), `assignment_kind` (group / personal_assumed / unknown), `group_no`, `group_basis`, `service_day` (the one led group's day; NULL when shared or none), `led_groups` (group_keys the person led while the map was held, e.g. `FRI,SAT-2`), `group_credit` (one / shared / non_leader / unknown; decisions log 2026-12-09), `lead_days`, `lead_basis`, `same_day_flag`, `data_flag`, `load_id` |
| `group_membership` | `publisher_id`, `group_no`, `valid_from`, `valid_to`, `basis`, `group_role` (overseer / servant / assistant / NULL member; groups page tags), `load_id` |
| `day_leaders` | `service_day`, `publisher_id`, `valid_from`, `valid_to`, `load_id` |
| `map_tags` | `map_number`, `tag` (e.g. flat, hilly, busy road), `tag_source`, `noted_on` |
| `pending_assignments` | `pending_id`, `map_number`, `group_no`, `service_day`, `entered_on`, `cleared_on`, `note` |
| `annotations` | `annotation_id`, `scope_type` (map / place / group / overall), `scope_key`, `date_from`, `date_to`, `trigger` (rule name or "manual"), `reason_text`, `source` (rule / ai / human), `status` (suggested / confirmed / dismissed), `created_on`, `updated_on` |
| `data_loads` | `load_id`, `source_type`, `source_file`, `data_as_of`, `loaded_at`, `rows_in`, `rows_changed` |
| `group_labels` | `group_key` (e.g. `SAT-1`, `WED`), `label` (e.g. "Group: 1"), `short_label` (e.g. "G1"), `sort_order`, `valid_from`, `valid_to` |

`assignment_kind`: `group` when the publisher belonged to a group at check-out (inside the reliable window),
`personal_assumed` when they did not (rare; a leader sometimes allows a personal assignment), otherwise `unknown`.
Personal assignments are left out of group variation and group comparisons.

### `identity.db` (in `private/identity/`; names live here only)

| Table | Columns |
|---|---|
| `people` | `publisher_id` (PK, random opaque ID), `display_name`, `moved_on` (date marked Moved; NULL while in the congregation) |
| `aliases` | `alias_text`, `publisher_id` |
| `import_unmatched` | `name_text`, `first_seen`, `row_count`, `resolution` |

Only the Groups and Import routes read it (to show and match names). Metrics, reports, the insight pack and the
what-to-assign screen work from `publisher_id` and group labels in `coverage.db` only.

## 7. Questions the tool answers (definitions)

Plain-language description first, then the column heading.

| Theme | Measure | Description | Heading |
|---|---|---|---|
| Whole territory | Time for a complete pass | Days for every map in scope to be covered once, in a rolling window. "All maps" is the main pass; the same figure is also shown per locality type and per place | `pass_days`, `pass_progress_pct` |
| Single map | Days out | Check-out to check-in. It is a booking length, **not** effort | `days_out` |
| | Days between coverings | Previous check-in to next check-out on the same map | `days_between_cover` |
| | Days since covered | Last check-in to today (maps out now are shown as "out", not as gaps) | `days_since_covered` |
| | Times covered | In the last 12 months | `times_covered_12m` |
| Balance | Evenness | Spread between the most and least recently covered maps, overall and per place | `gap_spread_days` |
| | Needs attention | Longest since covered, or out unusually long | `needs_attention_flag` |
| Groups (last 12 months only) | Coverage pace | Maps checked out per month, average days out, average gap on the maps they work, per group. No group-size adjustment: size is out of scope and depends on who is available on the day. Say so in the report | `maps_per_month`, `avg_days_out` |
| | Saturday groups side by side | Compare Group 1 to N; supports "what if we restructure" later | `group_no` |
| Assigning habit | Lead days | Days from check-out to the service day's next working date. Goal: assign at least a day before. Same-day assignment is treated as avoidable and reported as a **percentage of assignments by service day, never by person** | `lead_days`, `same_day_pct` |
| Trends | Month by month and rolling 12 months | Every figure above | `month`, `rolling_12m` |

Notes: Friday is the most common check-out day (294 of 1,146), which fits a "day before Saturday" habit.
The export's `Count` column (the user thinks it is "times done in the year starting 1 September") does not match a simple
tally of check-outs (about 9 of 70 maps match since 1 Sept). Keep `Count` as exported, compute our own figure,
and show both until the difference is understood. Campaigns: see the decisions log of 8 December 2026 (periods found
from the data, `assumed`; regular coverage counts regular check-outs only).

## 8. "What to assign" helper

Input: a group (number, or weekday) and an optional request. Output: a ranked shortlist, each with reasons in
plain words, for example *"Not covered for 214 days. This group last had this area 19 months ago.
Matches: close to town (assumed)."*. No hidden score.

1. **Coverage need.** The longer since a map was last covered, the higher it ranks. Maps currently out are excluded.
2. **Variety for the group.** Maps and places the group has not worked for a long time rank higher, recently worked ones lower.
   Uses the group's history only inside the reliable window; say when there is not enough history.
3. **Request match.** Each request is a **must** (filter) or a **prefer** (nudge).
   - *Distance to town:* from `distance_band`, derived from locality type and place. Start with City, SemiRural, Township,
     Rural, nearest first, labelled `assumed` until the user confirms or reorders.
   - *Terrain (flat, hilly):* the tool does not know terrain. It uses `map_tags` entered by the user and says
     "N maps tagged flat, the rest unknown". It never guesses.
4. **Exclusions.** `hold_flag` maps are never suggested. Maps in `pending_assignments` are treated as out.
5. **Requests come from group leaders.** A personal assignment is a rare manual exception the user enters.

Read-only: the user assigns in the existing app. The tool shows data as of the last import and prompts to add
anything assigned since (by either coordinator) to the pending list.

## 9. Anomalies, insights and human reasons (key design concept)

Goal: regularly surface things that look unusual, let the coordinator explain them, and keep the explanations.

**Monthly loop**

1. **Code computes** all metrics and **rule-based flags**, for example: a map out much longer than the 75th percentile,
   a map or place not covered for a long time, a group's share changing sharply against its own previous quarter,
   a rise in same-day assignments, data-quality issues. Thresholds live in `config.toml`.
2. **Insight pack.** The tool writes a name-free summary (markdown or JSON) holding the numbers, the flags, the
   existing confirmed reasons, and the data limits (for example, "group data starts at ..."). This is the **only**
   thing ever shown to an AI. It is generated to a file first, so there is no API key and no live connection at the start.
3. **AI drafts** short plain-language commentary and, for each flag, a question to the coordinator
   (for example, "Group 3's pace dropped in November. Is there a known reason?"). It must not invent causes.
   Its drafts are saved as annotations with `source = ai`, `status = suggested`.
4. **Human reviews** on the Notes screen: confirm, edit, dismiss, or add a reason of their own
   (`source = human`, `status = confirmed`), optionally with a date range ("road closed 3 to 20 Nov").
5. **Report** includes confirmed notes beside the relevant figure. Unexplained flags are listed under "Needs a reason",
   or hidden, depending on a setting.
6. **Memory.** Confirmed reasons are included in later insight packs so the same anomaly is not asked about twice
   and recurring causes become visible.

An AI API call may be added later, but only with the same name-free pack.

## 10. Screens

| Screen | Purpose |
|---|---|
| **Import** | Drop in the files, preview changes, resolve unmatched names, confirm |
| **Groups** | See Group 1 to N, move people, export the list (names are shown here and on Import only, masked by default; they come from `identity.db`) |
| **Week** | Edit each weekday's leader (carry-forward), see days with no group |
| **Quick answers** | The key measures as saved views, filterable by place, group and period |
| **What to assign** | The helper in section 8 |
| **Pending** | One-line entry for maps assigned since the last download |
| **Notes** | Flags, AI drafts, human reasons (section 9) |
| **Report** | Preview and save the monthly PDF; email sending later |

## 11. Monthly report (PDF to the recipient role)

Same layout every month. Every figure has a one-line definition under it. Footer: data as of, built on.
**No person's name appears anywhere in the report.** Groups are always shown by label.

### Group labels (one scheme for screens, reports and exports)

Defined once in `group_labels`, never built ad hoc, and never containing a person's name (so a change of leader
does not change the label).

| What | Label | Short form (tight tables) |
|---|---|---|
| Weekday group | "Group: Monday" ... "Group: Friday", "Group: Sunday" | Mon, Tue, ... Sun |
| Saturday numbered group | "Group: 1", "Group: 2", ... | G1, G2, ... |
| All weekday groups together | "Weekday groups (combined)" | Weekdays |
| Personal assignment (assumed) | "Personal (assumed)" | Personal |
| Publisher not in any group record | "No group recorded" | None |
| Before group records began | "Before group records" | Pre-groups |

Notes:
- Each weekday group is effectively one leader, so a per-weekday line in a report points at one person's pattern.
  Default the report to the combined weekday line; per-day lines stay available in the app. The user may choose otherwise.
- If Saturday groups are added or removed, add or close a `group_labels` row. Old reports keep the labels of the day.
- **Name-leak check:** before any PDF or export is saved, scan its text against every `display_name` and alias in
  `people` and block the output if one is found. Human notes (section 9) are free text, so this check also covers them,
  and the Notes screen warns when a note contains a known name.

1. Headline: maps covered this month, % of maps covered in the last 12 months, progress through the current pass.
2. Balance: coverage by place and locality type, plus the five maps longest since covered.
3. Groups (last 12 months only): Group: 1 to N (Saturday groups) side by side; weekday groups combined as one "Weekdays"
   line (each weekday group is effectively one person, so do not show them separately in the report).
4. Assigning habit: same-day assignment % by service day.
5. Trend: last 12 months of the main figures.
6. Notes: confirmed reasons, then "Needs a reason".
7. Data notes: maps out a long time, rows needing review, group-data limits and basis labels.

## 12. Build plan

| Phase | Deliverable |
|---|---|
| **0** | Skeleton, config, `.gitignore`, the two-file split and `core/identity/` boundary, random IDs, `check-leaks` command and pre-commit hook, `make-demo` (synthetic), canary-name test, SQLite migrations, tests running. **No real data is loaded until the canary test passes** |
| **1** | Import pipeline for all four sources, name-free `inspect` command, `data_loads`, data checks, Import screen (ask the user for files as described in section 4a) |
| **2** | Core metrics as SQL views and the Quick answers screen |
| **3** | Groups and Week screens (edit and export), carry-forward leaders, 12-month rule |
| **4** | What to assign helper, Pending, map tags and distance bands |
| **5** | Anomaly rules, annotations, insight pack, Notes screen |
| **6** | Monthly PDF |
| **7** | Later: hosting and iPhone home-screen app, email sending, optional Postgres/Supabase, Saturday leader alignment |

At the end of each phase, before the next starts, Claude re-checks the language and framework choice (section 3)
against what the next phase needs and reports a recommendation (open items, section 14).

## 13. Working agreements for the AI

- Read this file first. Build one phase at a time and keep the app runnable after each step.
- Never put real names, emails or real data in code, tests, logs, commit messages or examples. Use synthetic data.
  The AI assistant itself is a remote service: do not open, list or print anything in `private/` (`identity.db`, `inbox/`; they contain names) and do not
  paste them into chat. Ask the user for the file (section 4a) and for the name-free `inspect` output, headings or counts,
  and develop against the synthetic sample data.
- Do not weaken the leak protections in section 2a. Do not add a name column to `coverage.db` or import `core/identity/` outside the allowed routes.
- Never output a person's name in a report, PDF, email, export for others, or insight pack. Use group labels (section 11).
- Label every inferred value `assumed` and every unknown value `unknown`. Do not fill gaps silently.
- Write SQL for measures so they can be checked by hand. Add a test for each metric definition.
- Keep wording plain. Keep screens uncluttered. When a list is clearer than a diagram, use a list.
- When a requirement is unclear, ask one focused question, then record the answer below.

## 14. Open items

- Confirm the actual date the current groups started (default window starts 2025-12-07).
- Confirm distance order (City, SemiRural, Township, Rural) and whether finer ordering inside City is wanted.
- Meaning of `Count` in the status export (see section 7).
- Whether the second coordinator's assignments can be detected sooner than the next download.
- Where the Saturday leader list will come from, if the leader-alignment measure is wanted.
- Michael to make the choices for the unmatched publisher names (Import screen, Names to match), then import the
  map history again so they apply.
- Report recipient and send schedule (day of month).
- Source for past Sunday leaders: a run of weekly schedule exports looks like the source; confirm the layout through
  `inspect` in Phase 1.
- Whether the map history and status exports come from Deckhand too (if another site: check its terms, add its
  host to the pick-up).
- **Manual entries in the app** (Michael, 8 December): beyond CO visits, which data may be added, edited
  or deleted in the app is undecided (generally data not already imported). Rules so far in the decisions log.
- How to mark weeks with merged groups or all groups combined (likely the same screen as CO visits).
- **Language check at each phase boundary** (Michael, 7 December): is Python (FastAPI, Jinja, SQLite) still the right
  way to deliver the app as it evolves (screens, iPhone use, hosting, Windows integration such as window layout)?
  Claude writes a short comparison and a recommendation at the end of each phase; Michael decides.

## 15. Decisions log

| Date | Decision |
|---|---|
| 2026-12-07 | Project name Malavers.MapCoverage, folder `C:\Code\Personal\Malavers\Malavers.MapCoverage` (corrected the same day: the brief first said `C:\Code\Personal\Malavers.MapCoverage`; the real folder follows the `C:\Code\Personal\Malavers\` layout, with `Malavers.MapCoverage.code-workspace` at `C:\Code\Personal`) |
| 2026-12-07 | Session routine borrowed from Michael's other projects: `/start` and `/end` skills, `docs/HANDOVER.md` (where it stands, what's next), `.local/inbox/` for notes only. Raw data exports never go in `.local/inbox/`; they go in the identity inbox (section 2a) |
| 2026-12-07 | Python 3.13 with `venv` (already installed; `uv` is not installed and not needed) |
| 2026-12-07 | GitHub repo `malavers/Malavers.MapCoverage` (private), second account added as collaborator |
| 2026-12-07 | Python + SQLite + FastAPI/Jinja/htmx; run locally from VS Code; iPhone app later |
| 2026-12-07 | Names may be stored and used inside the local app, but only in a separate `identity.db` outside the project folder; `coverage.db` never holds a name; no name ever appears in reports or goes to an AI. Remote hosting would make names sensitive data |
| 2026-12-07 | Leak protection is structural and built in at Phase 0: two files, one code boundary, random IDs, leak scanner, synthetic demo data, canary-name test |
| 2026-12-07 | Reports use one label scheme (Monday group, Saturday Group 1, Weekday groups (combined), ...) plus a name-leak check before saving |
| 2026-12-07 | Saturday groups = the 5 groups in the Deckhand export; weekday leaders carry forward until changed |
| 2026-12-07 | Group comparisons limited to the reliable window (about 12 months); older data is map-level only |
| 2026-12-07 | Group size is out of scope; campaigns are not modelled as periods |
| 2026-12-07 | Anomalies get human reasons; AI only drafts from a name-free insight pack |
| 2026-12-07 | `publisher_id` is `P` plus 6 random characters (no 0/O/1/I), e.g. `P7KQ2MX`, from `secrets`; the masked display on screens is the ID itself. Python floor raised to 3.13 (code uses `Path.full_match`) |
| 2026-12-07 | Sunday has a leader, and it rotates weekly among a small rota (Michael). Sunday leaders are stored per Sunday, not carried forward; Mon to Fri still carry forward until changed |
| 2026-12-07 | Leak scanner split in two: `core/leakscan.py` (pure engine, given names, never opens `identity.db`) and `core/check_leaks.py` (CLI; opens `identity.db` read-only, never creates it). Allow-list additions: `core/check_leaks.py` and `tests/test_check_leaks.py`. Findings show a `publisher_id` or `unmatched-N`, never the name. Names match on whole words after normalising, with hyphens read both as a space and dropped; one-word aliases under 6 letters are counted as skipped. With no `identity.db` the hook still blocks forbidden file types and says names were not checked. `make-demo` deletes its output if the scan finds a name |
| 2026-12-07 | Canary test (Phase 0) runs a first-form import: parsers in `core/ingest/` (history, status, schedule, groups; they return rows with names and never open a database) and `core/ingest/pipeline.py`, which swaps names for IDs and writes an empty `coverage.db`. Allow-list addition: `core/ingest/pipeline.py`. History rows with an unmatched name are kept with `publisher_id` NULL and `data_flag = unmatched_name`; the name goes to `import_unmatched` in `identity.db`. Group membership from a groups import is `confirmed` from the import date. Report and insight pack are one-page and one-file stand-ins that open `coverage.db` read-only; the report takes a leak-check function from its caller and deletes the PDF if it fails. Logs use a filter that withholds any line containing a known name, re-reading names per line |
| 2026-12-07 | Weekly schedules can be assumed available for the past 12 months (Michael). So Sunday leaders, and weekday leader changes, can be known back about as far as the group window; older check-outs keep service day `unknown`. The schedule import must take many weekly files at once |
| 2026-12-07 | **Private folder and vault** (Michael; replaces the outside-the-project identity folder). Real data lives in git-ignored `private/` inside the repo, so he can navigate from the repo folder down on any laptop: `private/inbox/` (raw exports, deleted once imported, nothing raw retained), `private/identity/identity.db`, `private/coverage.db`. They move between laptops only as one encrypted file, `vault/mapcoverage.vault`, committed to this repo; the passphrase lives in Bitwarden and the app prompts for it when needed (no commands to remember; a start shortcut launches the app). Reason: the real goal is never exposing names publicly while working from two laptops and possibly hosting later, so the name-to-key mapping must travel, encrypted. A nested second repo was considered and rejected (two repos to keep in step, no gain over one encrypted file). Trade-off accepted: Claude Code is kept out of `private/` by deny rules, `.gitignore` and the `/start` and `/end` rules rather than by distance. `/start` and `/end` apply these rules |
| 2026-12-07 | Identity boundary allow-list lives in one place: `pyproject.toml` per-file-ignores for ruff `TID251`. `tests/test_boundary.py` reads the same list and also forbids naming the identity file outside `core/identity/`. Relative imports are banned so the rule can't be dodged. Expected future entries: the import pipeline, the leak scanner, the Groups and Import routes and their tests; each addition is logged here |
| 2026-12-07 | **Vault built** (Michael chose each point). Format: scrypt (N=2^17, r=8, p=1) + AES-256-GCM over a zip of `identity/identity.db` and `coverage.db`; a small plain header (format, key settings, nonce, random vault ID, save time; no names, no machine names) is authenticated with the data. `vault-state.json` in the private folder records the vault last opened or saved here and each database's hash, which gives the status (in step, this laptop changed, vault newer, both changed). The first save asks for the passphrase twice and needs 12+ characters; later saves must use the same passphrase as the existing vault. "Save to vault" commits and pushes only the vault file, after checking git uses the personal noreply identity; the hook lets `vault/mapcoverage.vault` through only after checking it is encrypted (structure, key strength, no database or zip in the clear, random-looking body). `Start Map Coverage.cmd` (and the VS Code task) runs `git pull --ff-only`, then starts the app on 127.0.0.1 only and opens the browser |
| 2026-12-07 | **Identity allow-list: `core/vault.py` and `tests/test_vault.py` added** (Michael chose this over moving the vault into `core/identity/`). The vault copies `identity.db` as sealed bytes to encrypt it and writes it back when opening; it never opens it as a database and has no way to look up a name. The app's Vault screen imports `core.vault`, not `core.identity`, so section 2a item 4 is unchanged. Moving the vault into `core/identity/` was rejected: the app and the `vault` command would then need the whole identity package, a wider door |
| 2026-12-07 | **Bitwarden fills the vault passphrase through its browser extension** (Michael asked how Bitwarden hooks in). The Vault page carries standard password-manager hints (fixed account `Map Coverage vault`, `new-password` on the first save, `current-password` after), and the app always runs at `http://127.0.0.1:8000` so the item's website matches. The app never talks to Bitwarden and never stores the passphrase. The Bitwarden CLI (`bw get password`) was rejected: it needs the master password typed in a terminal or a session key handled by the app, which exposes more than it saves |
| 2026-12-07 | **`inspect` built** (Phase 1 step 1). Runs on the private inbox by default; recognises each export by content. Columns of people (`Publisher`, `Assigned`, `Conductor`, groups-page names) are never printed: counts, coarse shapes (word count, comma, brackets) and stand-ins (`Name-A`). Map columns print values (map-name wording is still to be checked). Title and footer rows and unknown text print as shapes unless a known pattern; unexpected headings print with `[not expected]`. A final guard masks any person value, or any 5+ letter word of one, found in the output. Runs the real parsers and prints data-check counts and value-free errors. **Differs from 4a step 3:** no unmatched-name count, because that needs `identity.db` and would put `inspect` on the identity allow-list; the Import screen shows it instead |
| 2026-12-07 | **No scraping, no shared login** (Michael asked). Deckhand's terms say not to access the service "using a method other than the interface and instructions we provide" and not to share the account, so the app never logs in to Deckhand and Claude never uses Michael's credentials. Instead: **Downloads pick-up.** A file in the chosen downloads folder is listed only if (1) Windows' Mark of the Web note says it came from the Deckhand host (HostUrl, or ReferrerUrl when HostUrl is generic; `blob:` exports count), (2) its content is one of the four exports (expected sheet and every heading; groups page = at least two non-empty "Group N" lists), and (3) it is under 30 days old and directly in the folder. Recognised exports with no source note are listed unticked ("source unknown"); exports from another site are listed and can't be moved. Nothing moves until Michael clicks; a saved page's `_files` folder moves with it |
| 2026-12-07 | **Settings screen, Open Deckhand.** Per-laptop settings in `private/app-settings.json` (not in the vault): Edge profile (chosen from the profiles on the laptop), Deckhand address (default `https://deckhand.org.au/`; the pick-up's allowed site follows it), optional downloads folder (default: the chosen Edge profile's own download folder). "Open Deckhand" in the sidebar opens the address in that profile, so the app is opened first and Deckhand from it. The app warns when the downloads folder is cloud-synced (Michael is moving his profile's downloads to a local folder) |
| 2026-12-07 | **Side by side** (Michael asked). Open Deckhand starts Deckhand in its own new Edge window, then the app finds its own Edge window and the Deckhand window by title (Edge windows only) and sizes them to the two halves of the work area of the monitor the app is on, allowing for Windows' invisible borders. Windows' snap layouts can't be triggered from code, so this places the windows directly. Settings: on by default, app on the left by default |
| 2026-12-07 | **`/end` permits committing and pushing** (Michael). Running `/end` is approval to commit and push the session's finished work and records by explicit path; outside `/end`, Claude still asks before each commit. Recorded in the `/end` routine |
| 2026-12-08 | **Deckhand-style theme, teal top bar** (Michael chose it over a teal or navy sidebar). Values come from Deckhand's own computed styles, which Michael captured with a name-free console snippet: primary `#0080AB`, active `#00749A`, text `#222`, borders `#DEE2E6`, Noto Sans (falls back to Segoe UI) at weight 300 for headings, nav and buttons, flat cards, 2-3px corners, striped tables with bold headers. The sidebar is replaced by a teal top bar (Home, Import, Vault, Settings, a "Coming later" menu, data as of, Open Deckhand as a white button). This also gives more width when the app is side by side with Deckhand |
| 2026-12-08 | **One-click Close** (Michael asked). A Close button at the right of the top bar closes the app's and Deckhand's Edge windows (found by title, as for side by side; other Edge windows are left alone), then stops the app, and the start shortcut's console closes (it pauses only on an error). If the vault has unsaved changes it asks first: Save to vault, then close (Vault page with the passphrase), Close anyway, or Cancel; with a conflict it offers Go to Vault instead. So that closing the app window cannot take other tabs with it, the start shortcut now opens the app in its own new, normal Edge window in the profile chosen in Settings, the same one used for Deckhand (Michael chose a normal window over Edge's app mode, which hides the Bitwarden button; before a profile is chosen Edge uses its last-used one). Under `uvicorn --reload` Close closes the windows but the app keeps running |
| 2026-12-08 | **First real `inspect`: parsers fitted.** Map history and map status parsed as briefed (history: sheet `Map-History`, title row 1, headings row 2; extra sheet `S-13` ignored). Fitted: (1) weekly schedules have one sheet `Field Service Schedule`, headings on row 1, dates as text such as `2 November 2026` (now read; d/m/yyyy still accepted), Conductor sometimes blank; the date in the file name is the Sunday before the week; (2) the status footer `Report Generated: <d/m/yyyy h:mm:ss am>` sits in the Map Type column with Map No. blank, and the sheet has blank trailing columns (ignored); (3) the groups page labels are bold spans, not headings: a group's block is the largest element around its label holding no other label, and members are the text items after the label (layout confirmed by a second `inspect`; group sizes still to be confirmed by Michael). Observed: `Assigned` is also filled for maps that are in (it is the last holder); map names differ in spelling and bracketing between the two exports for the same number, so maps join on number and the status names are shown |
| 2026-12-08 | **History problems are flagged before any report** (Michael: they can be fixed in Deckhand and re-exported). `core/ingest/history_checks.py` finds unreadable dates, check-in before check-out, duplicate rows (same map, person, check-out), overlapping check-outs (out again before returned), dates after the export date, and a check-out still open in the history while the status says the map is in. Each is listed name-free (map number and name, dates, spreadsheet row, what to fix) on the Import screen after Check files and in `inspect`. **Warn, not block** (Michael chose this over blocking): the import still runs, the problems are stored per load in `history_problems` (migration 0002), and Home (later every report) shows a warning while the latest history load has any |
| 2026-12-08 | **Overlap rule fixed: campaigns are a separate stream** (Michael checked a flagged map in the real export: the "overlap" was a campaign check-out during an open regular one, which is normal lending). Overlaps are now checked within the regular check-outs and within the campaign check-outs, never across them; an overlap names the row of the clashing check-out |
| 2026-12-08 | **Campaigns are reported on** (Michael; replaces "campaigns are not modelled as periods" of 2026-12-07). Campaign check-outs are a large share of the history. (1) **Coverage stays separate, both shown** (Michael chose this over counting campaigns as worked or ignoring them): last worked, times worked and overdue use regular check-outs only, with the "including campaigns" value beside them; each map also shows its last campaign visit. (2) How campaign periods are known: see the later rows of this date. Statistics wanted: which maps campaigns cover often or never (per-map reach of N campaigns, by area), maps missed by recent campaigns. **Not** wanted: durations (campaign maps are always quick), people per campaign, claims that campaigns replace regular work (the data can't show cause). Exploration first: `explore-campaigns` (name-free, Michael runs it; also the Import screen's Campaign evaluation button) |
| 2026-12-08 | **No people or group figures for past campaigns** (Michael, after `explore-campaigns`). A single person often takes a large share of a campaign's check-outs: most likely a group leader at the time, checking out maps for the group. Groups change and people leave the pool, and there is no group history before `group_reliable_from`, so past campaign check-outs cannot be put down to a group and people counts per campaign would mislead. Campaign statistics are per map and per period only. Going forward, each groups-page import is kept as dated membership (`group_membership.valid_from`/`valid_to`), so later campaigns can be linked to the leader's group at the time, marked `assumed` |
| 2026-12-08 | **Campaign facts** (Michael). (1) Rural maps are not left out of campaigns on purpose: they are missed for lack of time, because each campaign has a set start and end date. So they stay in campaign reach and in the "missed by recent campaigns" list. (2) A campaign lasts weeks, not months: periods found over months are two or more campaigns, so the default gap that starts a new campaign is now 14 days (to be checked on the real history), and very small periods are flagged as a possible wrong Campaign tick. (3) Who a check-out is made to says little about groups: overseers or the territory servant sometimes check out for others; when volunteers or leaders are short, groups are merged into larger ones or all into one; and the CO visits twice a year and may take the place of the regular leaders. So group links stay `assumed` and per week, and weeks with merged groups or a CO visit will need marking (how: open item) |
| 2026-12-08 | **CO visits are entered in the app** (Michael). A screen to add, edit and delete visits (start and end date, optional note, no names), stored in `coverage.db` as human entries. Check-outs in those weeks are marked as a visit week, and group links for them are `unknown`. **Manual entries in general** (scope undecided, open item) follow these rules: only for data the exports don't carry; kept apart from imported rows and never overwritten by a re-import; marked `source = human` with created and changed dates; no names; shown as manual wherever they are used |
| 2026-12-08 | **Campaigns are recorded, with suggestions from the data** (Michael; refines the earlier choice to find periods from the data, after the 14-day run of `explore-campaigns`). No single gap splits the real history correctly: a short gap still joins some campaigns into periods of several months and leaves single stray ticks. So campaigns are stored as records (name, start, end; manual entries, `source = human`). The app presents the 14-day grouping as suggestions; Michael confirms, merges, splits, renames, corrects or deletes them in the app, and adds new campaigns there. Until confirmed, a suggested campaign's dates are `assumed`. A Campaign-ticked check-out outside every recorded campaign is listed as a history problem ("check the Campaign tick"). Confirmed for building from the same run: two values for coverage (campaigns clearly lower the overdue counts), per-map campaign reach (of N campaigns), maps missed by the last three campaigns (rural included) |
| 2026-12-08 | **Campaign shapes** (Michael). A campaign runs (1) for a calendar month, (2) from a start date for a number of weeks, or (3) from a start date to the date of an event (days long, not weeks). In every case Michael sets the actual start and end in the app; the app only suggests. Each record keeps its shape (`month`, `weeks`, `to_event`) with an optional event name and date. Suggestions: a cluster of campaign check-outs that falls mostly within one calendar month is offered as that month; otherwise the first and last check-out, rounded out to whole weeks; an event end can't be guessed and is left for Michael to set. Check-outs a few days before a start or after an end are offered as "belongs to this campaign?" rather than flagged straight away |
| 2026-12-08 | **How the import works** (Michael chose "build the import" and the one-card-per-file preview; the rules below are Claude's, open to change). Preview runs the whole import in one transaction, measures the changes with SQL, then rolls back; identity.db is opened read-only and new people get temporary IDs. Import runs the same steps and commits, then deletes the imported files (anything that is not an export stays in the inbox). Import refuses if the inbox changed since the preview. History and status are **full snapshots** and replace what is stored; a history missing more than max(10, 5%) of the stored rows is refused (probably exported with a date filter). A file **older than the last import of its kind** is refused (schedules excepted: they build up in `schedule_days`, any order, and `day_leaders` is rebuilt from them). An unchanged file still adds a `data_loads` row, so "data as of" moves on. **Assumed:** data as of = the file's saved date (status: its "Report Generated" date); `valid_to` is inclusive; a check-out covered by a membership row has group basis `confirmed`, one before the first groups snapshot but inside the reliable window gets the person's earliest group as `assumed`. Pending = the status shows a check-out newer than any in the history for that map (view `pending_from_status`). |
| 2026-12-08 | **Handovers** (Michael). Sometimes a map starts with one leader and passes to another mid-way: the map is still being worked, only the person directing it changes. Michael records it in Deckhand by setting the check-in to the next check-out's date. Rule (Michael chose "always"): when a check-in is on the same day as the next check-out of the same map and stream (regular or campaign), by a different person, it is a **handover, not a return**. Only regular to regular or campaign to campaign, **never between regular and campaign** (Michael) (`assignments.handover = 1`, assumed from the pattern). Coverage counts one working from the first check-out to the last check-in. A check-out before the previous check-in by someone else is still flagged as an overlap, and the fix text suggests this correction. |
| 2026-12-08 | **Handover notes** (Michael: "capture the handover counts, not as important reporting data but as notes"). Each handover becomes one map note in `annotations` (`trigger = 'handover'`, `source = 'rule'`, dated on the handover day), refreshed on every history import: kept while the handover is in the history, removed when it is not. Handovers are information only: not a metric, and not a flag that needs a reason. Counts come from SQL over these notes (per map, per period). |
| 2026-12-08 | **Downloads to inbox to import, nothing left behind** (Michael; Claude suggested the inbox clear-out). Downloads is only the landing place: **Move ticked, delete the rest** moves the ticked Deckhand exports to the inbox and sends every other Deckhand export there to the Recycle Bin, after showing what will happen. A name already in the inbox is flagged during the move: replace it (pre-ticked when the incoming file is newer) or keep both (the incoming file gets a number). The **inbox is a staging area for one import**: tick the files to use (newest of each kind pre-ticked, every weekly schedule), then Check, Preview import or Delete ticked. After a successful import the imported files are deleted and everything else in the inbox goes to the Recycle Bin. Anything wrongly removed can be downloaded again. |
| 2026-12-08 | **History problems: red and yellow** (Michael chose Claude's split). **Red** (not used in the numbers until fixed in Deckhand; rows stored as `needs_review`): check-in before check-out, unreadable date, date after the export date, checked out again by the **same** person before the return, open in the history but in per the status. **Yellow** (used, assumed; fixing optional): checked out again by **someone else** before the return, used as a handover on the next check-out date (`data_flag = 'handover_assumed'`); a duplicate, where the first row is used and the copy ignored. Home and reports warn only about red. Stored in `history_problems.severity`. |
| 2026-12-08 | **No collaborators on the repo** (Michael): only the `malavers` account has access; the business account is not a collaborator. Replaces the 2026-12-07 note that a second account was added. |
| 2026-12-08 | **Role titles in the publisher column** (Michael). Some history check-outs carry the CO's role title instead of a person's name; the import records it as an unmatched name and the leak check then treats the title as a name. So: docs write "CO", never the full title; the unmatched-names screen gets a **"Role, not a person"** choice, which the leak check skips and which marks those check-outs as CO visit work. |
| 2026-12-09 | **Names to match** (Michael chose the one-table layout, then set the choices). A card on the Import screen lists the unmatched history names (most rows first) with one of three choices each, or Choose… to leave it for later: **Merge** into a person already known (stored as an alias; only a close spelling is pre-selected; a shared surname is not, as it is usually a family member (changed 9 December after a test render); people marked Moved are merge targets too), **Moved** (no longer in this congregation: kept as a person with `people.moved_on` set, so their past rows get an ID; never called "inactive", which means something else for a person still in the congregation; **moving back** is automatic: a moved person seen again on the groups page or a schedule has `moved_on` cleared, and the import preview says how many moved back), or **Role** (a role title, not a person; the roles are a list in `core/roles.py`, only the CO for now, more added when found; the leak check skips role titles and the rows get `assignments.checkout_role`, migration 0004; CO = CO visit work). No Ignore. A Hide names button blurs names before screen sharing. Choices are stored in `identity.db` (migration 0002) and **apply at the next map history import** (a full snapshot): rows already imported carry no link back to their name, and keeping one is not worth a key column while no numbers are built. `core/ingest/names.py` is allow-listed so the app never imports `core.identity`. |
| 2026-12-09 | **Import page flow** (Michael chose all of Claude's recommendations from a clickable mock-up). Five numbered stages with sub-stages where useful (1.1, 1.2 ...): **1 Get exports** (a table of each export: needed when, last imported, in inbox; map history and map status every import, groups page when groups change, weekly schedule when a new week is out; a nudge when one is over 30 days old), **2 Preview** (runs by itself after Move to inbox, newest file of each kind; a Preview inbox button for files put there by hand), **3 Review** (red and yellow problems and Names to match, before Import; Save choices re-runs the preview so they apply to this import; names left on Choose… and red rows do not block), **4 Import** (one button), **5 Save to vault** (replaces the What next panel; the summary for Claude sits there while the app is built). A sticky bar across the top shows the stages (done, current, waiting, not needed); clicking one jumps to its card and outlines it briefly. Check files, Campaign evaluation and Delete move to a small Tools row in stage 2. Later: undoing a past name choice on a Names page; a copy of the bar on Home. **Every page design gets a full review with Michael after it is built.** |
| 2026-12-09 | **Import review redesign** (Michael, mock-up 3; replaces the Preview/Review part of "Import page flow"). Stages: 1 Get exports, **2 Review** (2.1 green What will change: history new/returned/corrections, status out/pending, what is assumed; 2.2 yellow; 2.3 red; 2.4 Names to match), **3 Import**, 4 Save to vault. **Every card needs a decision; colour says what happens to the rows in the numbers** (green: used as they are; yellow: used on a guess; red: not usable as entered, out until fixed or excluded; blue names: counted either way, only who is unknown), and a pill on each card says choose one / decided. **Yellow:** Accept all assumptions, or Select to change: tick rows, then per row Accept, the kind's alternative (entered twice: Keep both; overlap by another person: Keep dates as entered, both held it) or Exclude. **Red:** Exclude all and continue, or Select to exclude; Import waits until every red row is excluded (or fixed in Deckhand and re-exported). **Names:** each needs a choice, including Not sure yet (rows kept without a person; asked again next import). **Decisions are remembered** (coverage.db, by map, dates and kind; no names) so only new rows ask; rows decided earlier are **collapsed by default with a count**, and can be expanded to view or change. Import is disabled, with a list of what is still open, until every card is decided; the server checks the same. |
| 2026-12-09 | **Service day is a possibility, not a fact** (Michael). Leaders can lead several days, and a leader's group is assumed to help with the maps that leader assigned, so the data cannot say which day a map was actually worked. It can show which days were a possible option on the check-out date. Be careful about conclusions: where it is safe, just note what the data shows. Applies to `service_day` (section 5) and every report built on it. First version (weekday led, else Sat if in a group, else NULL; Sunday not counted) is a stand-in until this is designed. |
| 2026-12-09 | **Check-out role, not membership, points to the day** (Michael, still being talked through). On Saturday the group's overseer or assistant checks maps out; a weekday leader who is also in a Saturday group works the overseer's map as a member, not their own. So "in a numbered group, therefore Saturday" is weak. Likely reading: a weekday leader's check-out is for the day they lead; a Saturday overseer's or assistant's is for Saturday; anyone else's is unknown (possibly personal). All `assumed`. Needs the groups page role tags (now ignored at import); Michael confirmed they mark each Saturday group's overseer and assistant. **Suggestions page** (idea): as anomalies are found, record suggestions that could improve the reporting on their own page, and manage them by whether they would be meaningful, not merely interesting. Mock-up first. |
| 2026-12-09 | **Service groups and who checks out** (Michael). There are currently 11 service groups (number can change): Monday to Friday and Sunday groups from the weekly schedule ("Wednesday Group"), plus the Saturday groups ("Group 1" ... "Group 5") whose overseer or assistant is identified by the groups page tags. The groups page is there to find each Saturday group's most likely leader. Ideally only a group's overseer, assistant or that day's leader checks a map out. Exceptions: (1) someone who does not usually lead stands in as leader for a short time in place of another; (2) someone who is not the overseer or assistant has a map assigned, which may or may not be worked instead of the leader's map. **Reporting rates group effort, never people.** The check-out date rarely falls on the day the map is needed (it can), and maps are usually held over several days or weeks, so the test is not "leading on the check-out date". Consequence: a check-out belongs to the group(s) the person was a leader of at the time (overseer, assistant, or that day's leader in the schedule), not the group they are a member of; this replaces the membership basis for `group_no` on assignments (section 5), still `assumed`. |
| 2026-12-09 | **Check-outs by a non-leader, and by someone leading several groups** (Michael). Several groups at the time: shown under each group they lead, flagged "shared", `assumed`, never counted twice in totals. Wherever a shared check-out appears, it must show which groups it is shared between (e.g. "Shared: Group: Friday, Group: 2"). Not a leader of any group at the time: an anomaly to work through, not a settled category. For now flag them for Michael (a yellow-card question on the Import page or a new section after import; design with a mock-up) and surface them in reports as text notes, until he gives new direction. He may suggest how to handle them (ties in with the Suggestions page idea). |
| 2026-12-09 | **Group labels** (Michael): standard form "Group: <name>": "Group: 1" ... for the Saturday numbered groups, "Group: Wednesday" (and other weekdays, "Group: Sunday") for the schedule groups. Replaces "Monday group" / "Saturday Group 1" in the label table (section 8). |
| 2026-12-09 | **Map names, typos and inspect** (Michael). (1) The newest import's map names win: the status sets them; a history newer than the last status renames the maps it lists (same day: the status wins). Real wording is "City: Drayton (Parker St.)": type before the colon, place before the brackets. (2) Typo fixes are not remembered as a list: possible typos are flagged in Review as a yellow card, **2.5 Map names to check**, with a proposed edit and a reason; each needs a choice (Noted: I'll fix it in Deckhand / Not a typo), remembered for that exact name. Michael fixes the name in Deckhand; the next import brings it in. Checks: street abbreviation written unusually, and a word close to a word at least as common in other map names; a misspelt word with no look-alike is not caught. (3) `inspect` may show role words (Overseer, Servant, ...) and words from map names; whole person values stay masked. |
| 2026-12-09 | **Reporting is like weather data** (Michael, design loop page). Most reporting is not aimed at improving performance but at understanding trends and being prepared for them or planning around them: "we don't record weather to change the weather". So figures per group, weekday group or timing are planning information, never a reflection on a leader. Consequences: weekday groups are compared (each shown, not only combined; replaces the brief's "one combined Weekdays line" default); the assigning habit stays, shown as when check-outs happen relative to when the map is needed. Still never rank or rate people. |
| 2026-12-09 | **Report answers from the design loop page** (Michael). Campaigns: "including campaigns" beside each figure, from the Campaign flag; the Campaigns screen comes later. The export's Count column: left out of the report (kept in the app). Locality order: City, SemiRural, Township, Rural. Format: an HTML page first, then the PDF. Group start date (`group_reliable_from`): keep the assumed 7 Dec 2025, editable in the app. Report period: undecided; Michael leans to a rolling figure (new data pushes old out) with a snapshot kept each month. What counts as "covered" and what a "pass" is: to be asked again with worked examples. Groups measure: chose A (counted in each group, shared marked) but noted the recommendation (A and reach side by side) is fine: ask again. |
| 2026-12-09 | **Report version 1 starts from Michael's 25 Nov summary** (Michael shared the one-page "Territory Coverage Summary" he sent two weeks earlier; no names). It reports per area type, over a rolling 12 months: count of maps, duration (out to back) and interval (back to next out) as median (mean), open now; then observations and method notes. Version 1 is that summary rebuilt by the app from SQL, changed line by line on the design loop page (round 3), plus groups, which the first version lacked. Note: the summary uses "group" for area types; the report needs one meaning (asked). Differences to settle: the summary swapped 8 back-before-out dates (the app marks them red) and used all records (the app keeps campaigns apart). |
| 2026-12-09 | **Report version 1, line by line** (Michael, design loop page round 3). Period: rolling 12 months, refreshed monthly, each month saved. Area types table: Count plus "worked in the period"; duration as median with the usual range; interval as median with the usual range plus "waiting now"; open now plus "out 70+ days". Observations: drop the one repeating the interval column; list maps not worked in the period; name the longest waits since last worked; keep "out 70 days or more" with map numbers. Method notes and the earlier-records fallback kept, short, at the foot. Groups: a row per group (check-outs, maps reached, median held) and groups by area type. Check-out timing: days before the group's next meeting day (shared and non-leader left out, counted in a note). Words: "area type" for City, Rural ...; "group" only for service groups ("category" in the old report was a generic tool's word for a map). Area type names as in the map names: City, SemiRural, Township, Rural. Back-before-out dates: Review offers "Swap dates" per row (beside Exclude). Campaigns: the summary in two views, with and without campaigns. |
| 2026-12-09 | **Groups are compared, for balance** (Michael; refines "weather data"). Groups are compared, a kind of ranking, but to plan regrouping and balancing so the whole congregation shares the overall effort, not to judge leaders. Whether group change over time is in version 1 (rebuilt from history) or later (from saved months): not chosen yet. |
| 2026-12-09 | **Groups are a slice, like map and area type** (Michael). Every figure (duration, interval, worked in period, open now, timing, trends) is one calculation sliced by map, area type or group; groups get nothing special. "Over time" works the same for every slice: the rolling 12-month figures saved each month, and the same method rebuilt from the history where the data reach back. The only difference is how far back: group slices start at `group_reliable_from` (now 7 Dec 2025); map and area type slices go back to the start of the history. Design consequence: one figures engine with a slice dimension, not separate group code. Replaces the open card "groups over time". |
