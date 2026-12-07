"""check-leaks: scan files or folders, or the staged git changes, for every known name and alias (brief 2a item 6).

    check-leaks PATH [PATH ...]     scan files and folders
    check-leaks --staged            pre-commit mode: block forbidden file types, scan staged content
    check-leaks --install-hook      install the git pre-commit hook

Names come from identity.db, opened read-only and never created. Output shows a file, a location and a safe label
(publisher_id or "unmatched-N"), never a name. Exit code 1 means a leak or a blocked file.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from core.config import PROJECT_ROOT, load_config
from core.identity import IdentityError, open_identity_readonly
from core.leakscan import ScanResult, scan
from core.vault import check_vault_bytes

BLOCKED_SUFFIXES = {".db", ".sqlite", ".sqlite3", ".xlsx", ".xlsm", ".xls", ".csv", ".pdf", ".html", ".htm"}
BLOCKED_NAMES = {"config.toml", ".env"}
ALLOWED_PREFIXES = ("tests/fixtures/",)  # synthetic fixtures; still scanned for names
ALLOWED_HTML_PREFIXES = ("app/templates/",)
VAULT_PATH = "vault/mapcoverage.vault"  # committed only once check_vault_bytes says it is encrypted

HOOK = """#!/bin/sh
# Installed by "check-leaks --install-hook" (brief 2a). Never bypass with --no-verify.
if [ -x ".venv/Scripts/python.exe" ]; then PY=".venv/Scripts/python.exe"; else PY=".venv/bin/python"; fi
if [ ! -x "$PY" ]; then echo "check-leaks: .venv not found; set it up (README) before committing." >&2; exit 1; fi
exec "$PY" -m core.check_leaks --staged
"""


@dataclass
class NameSource:
    names: dict[str, str] = field(default_factory=dict)
    note: str | None = None  # why names are unavailable, if they are


def load_names(identity_dir: Path, app_mode: str = "normal") -> NameSource:
    try:
        store = open_identity_readonly(identity_dir, app_mode=app_mode)
    except IdentityError:
        return NameSource(note="demo mode: identity.db not opened, so names were not checked")
    if store is None:
        return NameSource(note="no identity.db yet, so there are no known names to check")
    with store:
        return NameSource(store.labelled_names())


def load_names_from_config() -> NameSource:
    cfg = load_config()
    return load_names(cfg.identity_dir, cfg.app_mode)


def check(paths: list[Path], source: NameSource | None = None) -> tuple[ScanResult, NameSource]:
    """Scan paths against the known names. Used by the CLI, make-demo and (later) report and export saving."""
    source = source if source is not None else load_names_from_config()
    return scan(paths, source.names, display_root=PROJECT_ROOT), source


def blocked_reason(rel: str) -> str | None:
    """Why a path must never be committed, or None (brief 2a item 10)."""
    path = PurePosixPath(rel)
    name, suffix = path.name.lower(), path.suffix.lower()
    if rel.startswith("private/"):
        return "private/ holds real data and never leaves this laptop"
    if rel.startswith("vault/") and rel != VAULT_PATH:
        return f"only {VAULT_PATH} may be committed under vault/"
    if rel.startswith(ALLOWED_PREFIXES):
        return None
    if name in BLOCKED_NAMES or name.startswith(".env."):
        return "config or secrets file"
    if name.endswith(("-wal", "-journal", "-shm")):
        return "database side file"
    if suffix in {".html", ".htm"} and rel.startswith(ALLOWED_HTML_PREFIXES):
        return None
    if suffix in BLOCKED_SUFFIXES:
        return f"{suffix} files may hold names or real data"
    return None


def _git(repo: Path, *args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True).stdout


def check_staged(repo: Path, source: NameSource) -> tuple[list[str], ScanResult]:
    """Block forbidden staged paths, then scan the staged content (the index, not the working copy)."""
    staged = [
        p for p in _git(repo, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").decode().split("\0") if p
    ]
    blocked = [f"{p}: blocked ({reason})" for p in staged if (reason := blocked_reason(p))]
    with tempfile.TemporaryDirectory(prefix="check-leaks-") as tmp:
        root = Path(tmp)
        for rel in staged:
            content = _git(repo, "show", f":{rel}")
            if rel == VAULT_PATH and (reason := check_vault_bytes(content)):
                blocked.append(f"{rel}: blocked (not a properly encrypted vault: {reason})")
            target = root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        result = scan([root], source.names, display_root=root)
    return blocked, result


def install_hook(repo: Path = PROJECT_ROOT) -> Path:
    hooks_path = subprocess.run(["git", "config", "core.hooksPath"], cwd=repo, capture_output=True, text=True).stdout
    if hooks_path.strip():
        raise SystemExit(f"check-leaks: core.hooksPath is set ({hooks_path.strip()}); install the hook there by hand.")
    hook = repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_bytes(HOOK.encode())  # LF line endings: sh needs them
    hook.chmod(0o755)
    return hook


def report(result: ScanResult, source: NameSource, blocked: list[str] | None = None) -> int:
    for line in blocked or []:
        print(f"BLOCKED  {line}")
    for finding in result.findings:
        print(f"LEAK     {finding.describe()}")
    for error in result.errors:
        print(f"WARNING  {error}")
    if source.note:
        print(f"NOTE     {source.note}")
    if result.names_skipped:
        print(f"NOTE     {result.names_skipped} one-word names shorter than 6 letters were not scanned")
    failed = bool(blocked) or not result.clean
    status = "FAILED" if failed else "clean"
    print(f"check-leaks: {status}. {result.files_scanned} files, {result.names_scanned} names checked.")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="check-leaks", description="Scan for known names (brief 2a).")
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--staged", action="store_true", help="pre-commit mode")
    parser.add_argument("--install-hook", action="store_true", help="install the git pre-commit hook")
    args = parser.parse_args(argv)

    if args.install_hook:
        print(f"check-leaks: hook installed at {install_hook()}")
        return 0
    source = load_names_from_config()
    if args.staged:
        blocked, result = check_staged(PROJECT_ROOT, source)
        if blocked or not result.clean:
            print(
                "Commit stopped. Unstage the file (git restore --staged <path>). If a name was ever committed, "
                "stop and tell Michael (brief 2b)."
            )
        return report(result, source, blocked)
    if not args.paths:
        parser.error("give one or more paths, or --staged")
    result, _ = check(args.paths, source)
    return report(result, source)


if __name__ == "__main__":
    sys.exit(main())
