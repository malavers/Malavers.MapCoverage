# Malavers.MapCoverage

Read [PROJECT_BRIEF.md](PROJECT_BRIEF.md) first: it is the single source of truth. Where things stand is in
[docs/HANDOVER.md](docs/HANDOVER.md). Sessions start with `/start` and end with `/end`.

Hard rules (the brief explains them; they override convenience):

- **No names, ever, outside `private/`.** All real data lives in the git-ignored `private/` folder in this repo:
  `private/inbox/` (raw exports, deleted once imported), `private/identity/identity.db` (names and keys),
  `private/coverage.db`. **Never open, list, search or print anything in `private/`**, and never open a raw export
  (`.xlsx`, saved `.html`) wherever it is. Ask Michael for the name-free `inspect` output (brief 4a). Develop against
  synthetic data.
- Real data travels between laptops **only** in the encrypted `vault/mapcoverage.vault`. Never commit anything else
  from `private/` or `vault/`. The passphrase lives in Michael's Bitwarden; never ask for it in chat, never store it.
- Only `core/identity/` opens `identity.db`. Never add a name column to `coverage.db`. Never weaken section 2a.
- Numbers come from SQL, not from AI. Inferred values carry `confirmed`, `assumed` or `unknown`.
- **Git:** add files by explicit path only (never `git add .` or `-A`), never `--no-verify`, never force-push. Identity
  comes from `~/.gitconfig-personal`: check `git config --show-origin user.email` before committing, never set a
  repo-local identity, never use `gh` (it is the work account). If a name is ever committed, stop and tell Michael.
- Ask one focused question when the brief is unclear; record the answer in the brief's decisions log.
