---
name: end
description: End a Malavers.MapCoverage session before /clear - tests and leak checks, handover and decisions recorded, memory saved, committed by explicit path and pushed.
disable-model-invocation: true
---

# /end: wrap up before /clear

Whatever isn't written down now is lost to the next session. Work through the steps, fix what's missing, and finish
with a short report. Follow CLAUDE.md throughout.

## 1. Where things stand
- `git fetch`, `git status -sb`, `git log --oneline origin/main..HEAD`, `git diff --stat`.
- `git config --show-origin user.email` must come from `~/.gitconfig-personal`. If not, stop; don't commit.
- Anything new in `.local/inbox/`? Process it as `/start` step 4 does, or list it for next time. A data export there
  must move to `private\inbox\`; never open it.
- Never open, list or search `private/`.

## 2. Tests and leak checks (once Phase 0 exists)
- `pytest -q` and `ruff check .`, output filtered to the summary. The canary test must pass before any commit.
- The pre-commit hook scans what is staged. Never bypass it. If it blocks a file, stop and tell Michael.
- Before Phase 0 is done, only `.gitignore`, `PROJECT_BRIEF.md` and `CLAUDE.md` may be committed.

## 3. Vault (once it exists)
- If real data changed this session (an import, notes, pending, name matching), remind Michael to click **Save to
  vault** in the app (it asks for the Bitwarden passphrase). Never ask for the passphrase in chat.
- If `git status` shows `vault/mapcoverage.vault` modified, commit it by explicit path; the pre-commit hook checks it is
  encrypted. Never commit anything else from `private/` or `vault/`.
- Before he switches laptops, the vault must be saved **and pushed**: the laptops cannot merge, the last save wins.

## 4. Records
- **docs/HANDOVER.md:** a dated bullet under "Where it stands" (what he asked for, what he chose, what is untested),
  and "What's next" up to date in its three parts: **Next session** (at most three Claude steps, in order),
  **Waiting on Michael** (with a rough time each), **Later**. Move finished items out into "Where it stands";
  drop answered ones.
- **Design loop page:** copy "Next session", "Waiting on Michael" and what was done into the BUILD list of the
  page source (path in the handover), put any new open decisions in ITEMS as option cards, then republish with
  `publish_files` (slug and `base_version` from `get_artifact`). The source lives in `.local/`, never in git.
- **PROJECT_BRIEF.md:** every decision he made goes in the decisions log with its reason; answered open items move
  out of section 14 into the log.
- **README.md:** only if setup or running changed.
- No names, data values or real figures in any of these.

## 5. Memory
Save anything durable about how Michael works that the repo doesn't record (update, don't duplicate).

## 6. Commit and push
- **Running `/end` is Michael's approval to commit and push** (decided 7 December 2026): the session's finished work
  and the records, without asking again. Everything else in CLAUDE.md still applies (explicit paths, the hook, the
  personal identity, no `private/`). Stop and ask only if something unexpected shows up (an unknown file, a blocked
  hook, a failing test).
- Add files **by explicit path**. Short plain message, no data values, no names, ending with the Co-Authored-By line
  from the session's attribution instructions. Commit at the end of each phase at least.
- Plain `git push` (never `gh`). If it fails, stop and tell him; don't change the remote or credentials.
- Confirm `main` matches `origin/main`.

## 7. Report
What was committed and pushed, whether the vault is saved and pushed, what is waiting on him, open questions. End with
"Ready for /clear." only if everything, the vault included, is pushed; otherwise say what is left.
