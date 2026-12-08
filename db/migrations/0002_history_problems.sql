-- History problems found at import (decisions log, 8 December 2026). Name-free: fixable in Deckhand, then re-export.
-- The import still runs; reports warn while the latest history load has problems.
CREATE TABLE history_problems (
    problem_id  INTEGER PRIMARY KEY,
    load_id     INTEGER NOT NULL REFERENCES data_loads (load_id),
    kind        TEXT    NOT NULL CHECK (kind IN ('unreadable', 'backwards', 'duplicate', 'overlap', 'future', 'open_but_in')),
    row_no      INTEGER NOT NULL,
    map_number  TEXT    NOT NULL,
    check_out   TEXT,
    check_in    TEXT
) STRICT;
