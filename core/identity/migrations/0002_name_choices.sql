-- Choices for unmatched history names (Import screen, "Names to match"). SQLite cannot change a CHECK, so the
-- table is rebuilt. 'alias': merged into an existing person (publisher_id). 'moved': a person no longer in this
-- congregation, created with people.moved_on set (publisher_id). 'role': a role title, not a person (role_code from
-- core/roles.py); the leak check skips it and its check-outs carry the role.

CREATE TABLE import_unmatched_new (
    name_norm     TEXT    PRIMARY KEY,
    name_text     TEXT    NOT NULL,
    first_seen    TEXT    NOT NULL,
    row_count     INTEGER NOT NULL DEFAULT 0,
    resolution    TEXT    CHECK (resolution IN ('alias', 'moved', 'role')),
    publisher_id  TEXT    REFERENCES people (publisher_id),
    role_code     TEXT,
    resolved_on   TEXT
) STRICT;

INSERT INTO import_unmatched_new (name_norm, name_text, first_seen, row_count, resolution)
SELECT name_norm, name_text, first_seen, row_count,
       CASE resolution WHEN 'alias' THEN 'alias' WHEN 'former_other' THEN 'moved' END
FROM import_unmatched ORDER BY rowid;

DROP TABLE import_unmatched;
ALTER TABLE import_unmatched_new RENAME TO import_unmatched;

-- Moved: the date a person was marked as no longer in this congregation; NULL while they are in it. Cleared when they
-- appear again on the groups page or a schedule (moved back). Replaces people.active, which is dropped. Never call a
-- moved person "inactive": that means something else here.
ALTER TABLE people ADD COLUMN moved_on TEXT;
ALTER TABLE people DROP COLUMN active;
