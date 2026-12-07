# Malavers.MapCoverage

A small local tool that supports the existing territory assignment app. It answers coverage questions, suggests
what to assign, and builds a monthly report. It never writes back to the assignment app. What it does and why is in
[PROJECT_BRIEF.md](PROJECT_BRIEF.md).

## Names stay out of this folder

Publisher names live only in `identity.db` and the raw-download inbox, in a folder **outside this project and outside
any cloud-synced folder** (set by `identity_dir` in `config.toml`, suggested `C:\MapCoverage-Identity\`).
`data\coverage.db` never holds a name. See brief section 2a.

## Set up (Windows, once)

Needs Python 3.13 or later.

```powershell
cd C:\Code\Personal\Malavers\Malavers.MapCoverage
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
copy config.example.toml config.toml   # then edit identity_dir if needed
check-leaks --install-hook             # git pre-commit leak scan (brief 2a); needed before any commit
```

## Leak scan

`check-leaks PATH` scans files or folders for every known name and alias in `identity.db` (opened read-only):
SQLite rows and raw bytes, PDF text, XLSX/CSV, HTML, logs. It prints the file, the place and the person's ID, never
the name. The pre-commit hook runs `check-leaks --staged`, which also blocks `.db`, `.xlsx`, `.csv`, `.html`,
`.pdf`, `config.toml` and `.env` files outright (synthetic files under `tests/fixtures/` excepted).

Create the identity folder with an `inbox\` folder inside it (outside OneDrive):

```powershell
New-Item -ItemType Directory -Force C:\MapCoverage-Identity\inbox
```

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
uvicorn app.main:app --reload            # real data (data\coverage.db)
$env:APP_MODE = "demo"; uvicorn app.main:app --reload   # demo data; never opens identity.db
```

Then open <http://localhost:8000>. To try it on the iPhone over home Wi-Fi, add `--host 0.0.0.0` and open
`http://<laptop IP>:8000`.
