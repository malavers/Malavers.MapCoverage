# Malavers.MapCoverage

A small local tool that supports the existing territory assignment app. It answers coverage questions, suggests
what to assign, and builds a monthly report. It never writes back to the assignment app. What it does and why is in
[PROJECT_BRIEF.md](PROJECT_BRIEF.md).

## Where real data lives

```
private\            never leaves this laptop (git-ignored, blocked by the commit hook)
  inbox\            drop new exports here; they are deleted once imported
  identity\         identity.db: names and the keys they map to
  coverage.db       working data, no names
vault\mapcoverage.vault   both databases, encrypted, for moving between laptops (committed)
```

Names live only in `identity.db`. Moving to the other laptop (one laptop at a time, brief section 2a):

1. On this laptop: **Save to vault** in the app (it asks for the passphrase from Bitwarden). It encrypts both
   databases, then commits and pushes only the vault file.
2. On the other laptop: double-click **Start Map Coverage.cmd** (or run the VS Code task "Start Map Coverage"). It
   pulls, starts the app and opens the browser; the app shows "The vault is newer" with **Open the vault**.

**Bitwarden:** keep the passphrase in an item with username `Map Coverage vault` and website
`http://127.0.0.1:8000`. On the Vault page, the Bitwarden browser extension fills it (click the extension or press
Ctrl+Shift+L). If the browser itself offers to save the passphrase, choose Never.

If both laptops changed since they were last in step, the app says so and does nothing until you tick "Go ahead
anyway"; the data it replaces is kept in `private\previous\`. The same from a terminal: `vault status`,
`vault save`, `vault open`. (Import-then-delete is still being built.)

## Set up (Windows, once)

Needs Python 3.13 or later.

```powershell
cd C:\Code\Personal\Malavers\Malavers.MapCoverage
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
check-leaks --install-hook             # git pre-commit leak scan (brief 2a); once per laptop, before any commit
```

## Inspect new exports

Save exports in `private\inbox\`, then run `inspect` and paste its output into chat. It prints sheet names,
headings, column types, row counts, date ranges, data checks and a few sample rows, with every person masked
(`Name-A`); map numbers and map names are shown. It never prints a name, and never opens `identity.db`.

## Leak scan

`check-leaks PATH` scans files or folders for every known name and alias in `identity.db` (opened read-only):
SQLite rows and raw bytes, PDF text, XLSX/CSV, HTML, logs. It prints the file, the place and the person's ID, never
the name. The pre-commit hook runs `check-leaks --staged`, which also blocks `.db`, `.xlsx`, `.csv`, `.html`,
`.pdf`, `config.toml` and `.env` files and anything in `private\` outright (synthetic files under `tests/fixtures/`
excepted).

## Check

```powershell
pytest
ruff check .
ruff format --check .
```

## Demo data

`make-demo` builds a synthetic, name-free database at `data\demo\coverage.db` (fake maps, fake activity, fake IDs
starting with `D`). It never touches the real `coverage.db` or `identity.db`. Use `--force` to rebuild, `--seed N`
for a different fake world.

```powershell
make-demo --force
```

## Run

Double-click `Start Map Coverage.cmd`, or:

```powershell
uvicorn app.main:app --reload            # real data (private\coverage.db)
$env:APP_MODE = "demo"; uvicorn app.main:app --reload   # demo data; never opens identity.db
```

Then open <http://127.0.0.1:8000>. To try it on the iPhone over home Wi-Fi, use demo mode only, add
`--host 0.0.0.0` and open `http://<laptop IP>:8000`. With real data the app stays on this laptop (127.0.0.1): its
Vault screen can replace the databases.
