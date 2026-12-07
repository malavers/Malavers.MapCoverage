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

Names live only in `identity.db`. Moving to the other laptop: save to the vault in the app, commit and push; on the
other laptop pull and start the app, which asks for the vault passphrase (kept in Bitwarden). One laptop at a time.
See brief section 2a. (The vault, the start shortcut and import-then-delete are being built.)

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

```powershell
uvicorn app.main:app --reload            # real data (private\coverage.db)
$env:APP_MODE = "demo"; uvicorn app.main:app --reload   # demo data; never opens identity.db
```

Then open <http://localhost:8000>. To try it on the iPhone over home Wi-Fi, add `--host 0.0.0.0` and open
`http://<laptop IP>:8000`.
