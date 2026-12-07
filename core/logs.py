"""Logging with a name backstop (brief 2a item 5).

Code should never log row values. As a second layer, NameRedactingFilter withholds any log line (message or
exception text) that contains a known name, replacing it with a note that carries only the safe label.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from pathlib import Path

from core.leakscan import NameIndex

LOGGER_NAME = "mapcoverage"


Names = Mapping[str, str] | Callable[[], Mapping[str, str]]


class NameRedactingFilter(logging.Filter):
    """Given fixed names, or a function returning the current names (re-read per line, so people added during an
    import are covered straight away)."""

    def __init__(self, names: Names):
        super().__init__()
        self._source = names
        self._index = None if callable(names) else NameIndex(names)

    def filter(self, record: logging.LogRecord) -> bool:
        text = record.getMessage()
        if record.exc_info:
            text += " " + logging.Formatter().formatException(record.exc_info)
        index = self._index if self._index is not None else NameIndex(self._source())
        labels = index.find(text)
        if labels:
            record.msg = f"[log line withheld: it contained a known name ({', '.join(sorted(labels))})]"
            record.args = ()
            record.exc_info = None
            record.exc_text = None
        return True


def get_logger() -> logging.Logger:
    return logging.getLogger(LOGGER_NAME)


def add_file_log(path: Path, names: Names) -> logging.Handler:
    """Log to a file with the name filter on the handler. Returns the handler so the caller can remove it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    handler.addFilter(NameRedactingFilter(names))
    logger = get_logger()
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return handler
