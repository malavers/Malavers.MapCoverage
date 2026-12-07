-- coverage.db: shareable, contains NO names, ever (brief 2a, section 6).
-- People appear only as opaque random publisher_id values minted by core/identity/.
-- Dates are ISO text (YYYY-MM-DD). Basis labels are 'confirmed', 'assumed' or 'unknown'.

CREATE TABLE data_loads (
    load_id       INTEGER PRIMARY KEY,
    source_type   TEXT    NOT NULL CHECK (source_type IN ('history', 'status', 'schedule', 'groups', 'demo')),
    source_file   TEXT,
    data_as_of    TEXT,
    loaded_at     TEXT    NOT NULL,
    rows_in       INTEGER,
    rows_changed  INTEGER
) STRICT;

CREATE TABLE maps (
    map_number            TEXT    PRIMARY KEY,
    map_type              TEXT,
    locality_type         TEXT    CHECK (locality_type IN ('City', 'SemiRural', 'Township', 'Rural')),
    place                 TEXT,
    map_name              TEXT    NOT NULL,
    distance_band         INTEGER,
    distance_band_source  TEXT    CHECK (distance_band_source IN ('confirmed', 'assumed', 'unknown')),
    in_coverage           INTEGER NOT NULL DEFAULT 1 CHECK (in_coverage IN (0, 1)),
    hold_flag             INTEGER NOT NULL DEFAULT 0 CHECK (hold_flag IN (0, 1)),
    hold_reason           TEXT
) STRICT;

CREATE TABLE publishers (
    publisher_id  TEXT PRIMARY KEY,
    first_seen    TEXT,
    last_seen     TEXT
) STRICT;

CREATE TABLE assignments (
    assignment_id    INTEGER PRIMARY KEY,
    map_number       TEXT    NOT NULL REFERENCES maps (map_number),
    publisher_id     TEXT    REFERENCES publishers (publisher_id),
    check_out        TEXT    NOT NULL,
    check_in         TEXT,
    days_out         INTEGER,
    status           TEXT    NOT NULL CHECK (status IN ('returned', 'out', 'needs_review')),
    campaign_flag    INTEGER NOT NULL DEFAULT 0 CHECK (campaign_flag IN (0, 1)),
    assignment_kind  TEXT    NOT NULL DEFAULT 'unknown'
                             CHECK (assignment_kind IN ('group', 'personal_assumed', 'unknown')),
    group_no         INTEGER,
    group_basis      TEXT    NOT NULL DEFAULT 'unknown' CHECK (group_basis IN ('confirmed', 'assumed', 'unknown')),
    service_day      TEXT    CHECK (service_day IN ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')),
    lead_days        INTEGER,
    lead_basis       TEXT    NOT NULL DEFAULT 'unknown' CHECK (lead_basis IN ('confirmed', 'assumed', 'unknown')),
    same_day_flag    INTEGER CHECK (same_day_flag IN (0, 1)),
    data_flag        TEXT,
    load_id          INTEGER REFERENCES data_loads (load_id)
) STRICT;

CREATE INDEX ix_assignments_map ON assignments (map_number, check_out);
CREATE INDEX ix_assignments_publisher ON assignments (publisher_id, check_out);

CREATE TABLE group_membership (
    publisher_id  TEXT    NOT NULL REFERENCES publishers (publisher_id),
    group_no      INTEGER NOT NULL,
    valid_from    TEXT    NOT NULL,
    valid_to      TEXT,
    basis         TEXT    NOT NULL CHECK (basis IN ('confirmed', 'assumed', 'unknown')),
    load_id       INTEGER REFERENCES data_loads (load_id),
    PRIMARY KEY (publisher_id, valid_from)
) STRICT;

CREATE TABLE day_leaders (
    service_day   TEXT    NOT NULL CHECK (service_day IN ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sun')),
    publisher_id  TEXT    REFERENCES publishers (publisher_id),  -- NULL: no leader for that period
    valid_from    TEXT    NOT NULL,
    valid_to      TEXT,
    load_id       INTEGER REFERENCES data_loads (load_id),
    PRIMARY KEY (service_day, valid_from)
) STRICT;

CREATE TABLE map_tags (
    map_number  TEXT NOT NULL REFERENCES maps (map_number),
    tag         TEXT NOT NULL,
    tag_source  TEXT NOT NULL DEFAULT 'human',
    noted_on    TEXT,
    PRIMARY KEY (map_number, tag)
) STRICT;

CREATE TABLE pending_assignments (
    pending_id   INTEGER PRIMARY KEY,
    map_number   TEXT NOT NULL REFERENCES maps (map_number),
    group_no     INTEGER,
    service_day  TEXT CHECK (service_day IN ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')),
    entered_on   TEXT NOT NULL,
    cleared_on   TEXT,
    note         TEXT
) STRICT;

CREATE TABLE annotations (
    annotation_id  INTEGER PRIMARY KEY,
    scope_type     TEXT NOT NULL CHECK (scope_type IN ('map', 'place', 'group', 'overall')),
    scope_key      TEXT,
    date_from      TEXT,
    date_to        TEXT,
    trigger        TEXT NOT NULL,
    reason_text    TEXT,
    source         TEXT NOT NULL CHECK (source IN ('rule', 'ai', 'human')),
    status         TEXT NOT NULL CHECK (status IN ('suggested', 'confirmed', 'dismissed')),
    created_on     TEXT NOT NULL,
    updated_on     TEXT
) STRICT;

-- One label scheme for screens, reports and exports (brief section 11). Never a person's name.
-- valid_from NULL means "from the start". Saturday groups (SAT-1 ...) are added by the groups import.
CREATE TABLE group_labels (
    group_key    TEXT    NOT NULL,
    label        TEXT    NOT NULL,
    short_label  TEXT    NOT NULL,
    sort_order   INTEGER NOT NULL,
    valid_from   TEXT,
    valid_to     TEXT,
    UNIQUE (group_key, valid_from)
) STRICT;

INSERT INTO group_labels (group_key, label, short_label, sort_order) VALUES
    ('MON',      'Monday group',              'Mon',        10),
    ('TUE',      'Tuesday group',             'Tue',        11),
    ('WED',      'Wednesday group',           'Wed',        12),
    ('THU',      'Thursday group',            'Thu',        13),
    ('FRI',      'Friday group',              'Fri',        14),
    ('SUN',      'Sunday group',              'Sun',        16),
    ('WEEKDAYS', 'Weekday groups (combined)', 'Weekdays',   20),
    ('PERSONAL', 'Personal (assumed)',        'Personal',   90),
    ('NONE',     'No group recorded',         'None',       91),
    ('PRE',      'Before group records',      'Pre-groups', 92);
