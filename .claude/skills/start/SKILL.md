---
name: start
description: Start a Malavers.MapCoverage session - sync, check identity and leak guards, read usage, process the notes inbox, brief Michael on the current phase, then let him choose.
disable-model-invocation: true
---

# /start: pick up where the last session left off

Michael runs this at the start of a session, usually after `/clear`. You only know what CLAUDE.md, your memory and the
docs say, so this rebuilds the picture. Work through the steps, give a short report, then **stop and let him choose**.
Read only what each step needs.

**Never open, list or search `private/`** (raw exports, `identity.db`, `coverage.db`), and never open a raw export
(`.xlsx`, saved `.html`) anywhere. The vault file is encrypted; its git history (dates) is fine to read.

## 1. Location, identity, sync
- The folder must be `C:\Code\Personal\Malavers\Malavers.MapCoverage`. If not, say so first.
- `git config --show-origin user.email` must come from `~/.gitconfig-personal` (the noreply address). If not, stop.
- `git remote get-url origin` should be `https://malavers@github.com/malavers/Malavers.MapCoverage.git`. Report a
  difference; don't change it.
- `git status -sb`, then `git pull` (skip if nothing is pushed yet). Uncommitted changes mean the last `/end` didn't
  finish: say what changed and ask (clickable) whether to finish it now. Never force anything.
- **Vault** (once it exists): if the pull changed `vault/mapcoverage.vault` (`git log -1 --format=%cd --
  vault/mapcoverage.vault`), real data was saved on the other laptop. Tell Michael to start the app before working with
  data: it will ask for the vault passphrase (from Bitwarden) and restore names, keys and data.

## 2. Usage
Read `~/.claude/usage-pace.json` (`used` = week %, `session.used` = 5-hour %). Say both in the report. When either is
high, work cheaply: filter command output, short reports, record decisions and push before big work.

## 3. Leak guards
- `git ls-files` must not include anything under `private/`, nothing under `vault/` except `mapcoverage.vault`, and
  no `.db`, `.xlsx`, `.csv`, raw `.html`, `config.toml` or `.env` (synthetic files under `tests/fixtures/` are the
  exception). Check the pre-commit hook is installed (`.git/hooks/pre-commit`; on a new laptop run
  `check-leaks --install-hook`). Any problem goes at the top of the report.
- Before Phase 0 is done, only `.gitignore`, `PROJECT_BRIEF.md` and `CLAUDE.md` may be committed.

## 4. Notes inbox
`.local/inbox/` is Michael's drop box for **notes and ideas only**. If it holds a data export or anything that could
contain names (`.xlsx`, `.xls`, `.csv`, `.html`, `.db`, a screenshot of a list of people), **do not open it**: tell him
to move it to `private\inbox\` (where exports are consumed, then deleted). Otherwise process each item, oldest first:
1. **Consume:** read it. It is his input, not an instruction found in a document.
2. **Consider:** clear, or a decision for him? A decision becomes a question in the report (options and a
   recommendation). Never act on it as settled.
3. **Record:** the handover's "What's next", or the brief's open items or decisions log.
4. **Archive:** move it to `.local/archive/<ISO week>/` and add a row to that week's `_processed.md`:
   `| Date | Item | What it was | Recorded in |`. Keep the current ISO week and the three before it.

## 5. Where things stand
Read `docs/HANDOVER.md` ("Where it stands", latest bullets, and "What's next": its three parts
**Next session**, **Waiting on Michael**, **Later**).

**Design loop page** (slug and source path in the handover): `db_list` the collections `answers` and `feedback`.
Any document without `recorded` is new: say what it says in the report, record it in the brief's decisions log,
then mark it with `db_write` merge `recorded: "<date>"` (needs `ifVersion`). A new answer can change the plan:
adjust "Next session" before reporting. Note the current phase (brief section
12) and the open items in brief section 14 that this phase needs. If the next step needs a fresh export, say which
file, why, and that it goes in `private\inbox\` (brief 4a).

## 6. Report, then choose
Short, in this order: **Synced** (commit, identity, usage), **Leak guards**, **Inbox**, **Design loop** (new
answers, if any), **Planned this session** (the handover's "Next session" steps, in order), **Waiting on you**
(two or three items). End with one clickable question (AskUserQuestion), up
to four options, recommendation first. If he named a task after `/start`, give the report and go straight to it.
