"""vault: status, save or open the encrypted vault from the command line. The app does the same with buttons.

    vault status
    vault save [--force] [--no-send]   encrypt both databases into the vault, then commit and push it
    vault open [--force]               replace this laptop's databases with the vault's

The passphrase is asked for (not echoed) and never stored. Keep it in Bitwarden.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from core.config import load_config
from core.vault import CONFLICT, Vault, VaultError
from core.vault_git import publish_vault

DESCRIBE = {
    "empty": "No vault and no data on this laptop yet.",
    "in_sync": "This laptop and the vault are in step.",
    "local_changed": "This laptop has changes that are not in the vault. Save to the vault.",
    "vault_newer": "The vault is newer than this laptop's data. Open the vault.",
    "conflict": "Both changed: this laptop has changes and the vault was saved elsewhere since.",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vault", description="Encrypted vault for moving between laptops.")
    parser.add_argument("action", choices=["status", "save", "open"])
    parser.add_argument("--force", action="store_true", help="go ahead even when both sides changed")
    parser.add_argument("--no-send", action="store_true", help="save without committing and pushing")
    args = parser.parse_args(argv)

    try:
        vault = Vault.from_config(load_config())
        status = vault.status()
        if args.action == "status":
            print(DESCRIBE[status.state])
            if status.vault_saved_at:
                print(f"Vault saved {status.vault_saved_at.astimezone():%d %b %Y %H:%M}.")
            return 0
        if status.state == CONFLICT and not args.force:
            print(f"vault: {DESCRIBE[CONFLICT]} Use --force to {args.action} anyway.")
            return 1
        passphrase = getpass.getpass("Vault passphrase: ")
        if args.action == "save":
            if not status.vault_exists and getpass.getpass("Same again: ") != passphrase:
                print("vault: the two passphrases differ; nothing saved.")
                return 1
            header = vault.save(passphrase, force=args.force)
            print("vault: saved.")
            if not args.no_send:
                print(publish_vault(vault.vault_file, header.saved_at).message)
        else:
            vault.open(passphrase, force=args.force)
            print("vault: opened. This laptop now has the vault's data.")
        return 0
    except VaultError as exc:
        print(f"vault: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
