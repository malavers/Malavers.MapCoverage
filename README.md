# Malavers.MapCoverage

A small local tool that supports the existing territory assignment app. It answers coverage questions, suggests
what to assign, and builds a monthly report. It never writes back to the assignment app. What it does and why is in
[PROJECT_BRIEF.md](PROJECT_BRIEF.md).

## Day to day (start here)

You use it in the browser; no typing needed.

| To do this | Click |
|---|---|
| Start the app | Desktop shortcut **Map Coverage**, or double-click `Start Map Coverage.cmd` in this folder. A black window opens (keep it open; that is the app running) and the app opens in its own Edge window (the profile chosen in Settings) at <http://127.0.0.1:8000> |
| Stop the app | **Close** (top bar, right): closes the Deckhand window and the app window and stops the app. It asks first if the vault has unsaved changes. Closing the black window also works |
| First time on a laptop | **Settings**: choose the Edge profile you use for Deckhand, save |
| Bring in new exports | **Open Deckhand** (top bar) > download the exports > **Import** > tick the files found in Downloads > **Move ticked to inbox** > **Check files** > **Copy** > paste to Claude (only while the importer is being built) |
| Move to the other laptop | **Vault** > **Save to vault** (passphrase from the Bitwarden extension). On the other laptop just start the app: it pulls and offers **Open the vault** |
| Work with Claude | In VS Code, open the Claude panel, type `/start` at the beginning and `/end` when finishing |

From VS Code instead of the desktop: `Ctrl+Shift+P` > **Tasks: Run Task** > **Start Map Coverage**.

**If you are coming from C#:**

| Here | Like in .NET |
|---|---|
| `.venv\` | the restored packages (`bin`/`obj` + NuGet cache) for this project only |
| `pyproject.toml` | the `.csproj`: dependencies and command names |
| `pip install -e ".[dev]"` | `dotnet restore` (once per laptop, and after a dependency is added) |
| `.venv\Scripts\Activate.ps1` | puts this project's commands (`pytest`, `inspect`, `vault`...) on the terminal's path; the prompt shows `(.venv)` |
| `pytest` | `dotnet test` |
| `uvicorn app.main:app --reload` | `dotnet watch run` |
| `ruff check .` / `ruff format .` | analyzers / `dotnet format` |

Terminal in VS Code: ``Ctrl+` `` (opens PowerShell in this folder). You only need it for the commands in the sections
below; daily use is the browser.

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

In the app: **Import** (top right), **Open folder**, save the exports there, **Check files**, look the result over,
**Copy** and paste it into chat. From a terminal the same is `inspect`. It prints sheet names,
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
