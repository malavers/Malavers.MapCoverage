-- Decisions made on the Import screen's Review for yellow and red history rows (decisions log, "Import review
-- redesign"). Remembered, so each history import (a full snapshot) only asks about new rows. No names: the key is
-- kind|map|check-out|check-in (core/ingest/decisions.py).
CREATE TABLE row_decisions (
    problem_key  TEXT PRIMARY KEY,
    decision     TEXT NOT NULL CHECK (decision IN ('accept', 'keep_both', 'keep_as_entered', 'exclude')),
    decided_on   TEXT NOT NULL
) STRICT;
