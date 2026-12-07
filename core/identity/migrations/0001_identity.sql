-- identity.db: lives OUTSIDE the project folder (identity_dir). Names live here and nowhere else (brief 2a).

CREATE TABLE people (
    publisher_id  TEXT    PRIMARY KEY,           -- random opaque ID, never derived from the name
    display_name  TEXT    NOT NULL,
    active        INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
) STRICT;

CREATE TABLE aliases (
    alias_norm    TEXT PRIMARY KEY,              -- normalised form used for matching
    alias_text    TEXT NOT NULL,                 -- as written
    publisher_id  TEXT NOT NULL REFERENCES people (publisher_id)
) STRICT;

CREATE TABLE import_unmatched (
    name_norm   TEXT    PRIMARY KEY,
    name_text   TEXT    NOT NULL,
    first_seen  TEXT    NOT NULL,
    row_count   INTEGER NOT NULL DEFAULT 0,
    resolution  TEXT    CHECK (resolution IN ('alias', 'former_other', 'ignore'))
) STRICT;
