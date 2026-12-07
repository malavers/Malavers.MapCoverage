"""Send the vault to GitHub after a save: commit only the vault file, then push (brief 2a, decisions log).

The commit goes through the normal pre-commit hook, which checks the file is encrypted. Nothing else that happens to
be staged is included. The identity must be the personal noreply address (brief 2b); otherwise nothing is committed.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

PERSONAL_EMAIL_SUFFIX = "@users.noreply.github.com"


@dataclass(frozen=True)
class PublishResult:
    committed: bool
    pushed: bool
    message: str  # plain words for the app; never file content


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)


def publish_vault(vault_file: Path, saved_at: datetime, repo: Path | None = None) -> PublishResult:
    if repo is None:
        top = _git(vault_file.parent, "rev-parse", "--show-toplevel") if vault_file.parent.is_dir() else None
        if top is None or top.returncode != 0:
            return PublishResult(False, False, "Saved, but not sent: the vault folder is not in a git repository.")
        repo = Path(top.stdout.strip())
    try:
        rel = vault_file.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        return PublishResult(False, False, "Saved, but not sent: the vault file is outside the repository.")
    email = _git(repo, "config", "user.email").stdout.strip()
    if not email.endswith(PERSONAL_EMAIL_SUFFIX):
        return PublishResult(False, False, "Saved, but not sent: git is not using the personal identity (brief 2b).")

    added = _git(repo, "add", "--", rel)
    if added.returncode != 0:
        return PublishResult(False, False, "Saved, but git could not stage the vault file.")
    if _git(repo, "diff", "--cached", "--quiet", "--", rel).returncode == 0:
        return PublishResult(False, False, "Saved. The vault file had not changed, so there was nothing to send.")

    stamp = saved_at.astimezone().strftime("%d %b %Y %H:%M").lstrip("0")
    commit = _git(repo, "commit", "-m", f"Vault: saved {stamp}", "--", rel)
    if commit.returncode != 0:
        return PublishResult(False, False, "Saved, but the commit was stopped (the leak check may have refused it).")

    push = _git(repo, "push")
    if push.returncode != 0:
        return PublishResult(True, False, "Saved and committed, but not pushed (offline?). It goes with the next push.")
    return PublishResult(True, True, "Saved and sent to GitHub. Pull on the other laptop (the start shortcut does).")
