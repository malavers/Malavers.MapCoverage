"""Text helpers shared by identity matching and the leak scanner. No database access here."""

from __future__ import annotations

import unicodedata

_DROP = str.maketrans("", "", "'’‘`.")


def normalise_name(text: str) -> str:
    """Match key for a name: no accents, case-folded, apostrophes and full stops dropped, other punctuation a space."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    plain = plain.casefold().translate(_DROP)
    spaced = "".join(ch if ch.isalnum() else " " for ch in plain)
    return " ".join(spaced.split())
