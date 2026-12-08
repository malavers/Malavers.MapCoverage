-- Phase 1 import (decisions log, 8 December 2026). Name-free: people appear only as publisher_id.

-- The latest map status export, one row per map: truth for "what is out now". Replaced by each status import.
CREATE TABLE map_status (
    map_number    TEXT    PRIMARY KEY REFERENCES maps (map_number),
    is_out        INTEGER NOT NULL CHECK (is_out IN (0, 1)),
    check_out     TEXT,
    check_in      TEXT,       -- when out, the PREVIOUS return
    publisher_id  TEXT    REFERENCES publishers (publisher_id),  -- NULL: not out, or the name is unmatched
    load_id       INTEGER REFERENCES data_loads (load_id)
) STRICT;

-- Every schedule day seen in any weekly schedule import. day_leaders is rebuilt from these (carry forward on
-- weekdays, one row per Sunday), so schedules can be imported in any order and more than once.
CREATE TABLE schedule_days (
    on_date       TEXT NOT NULL,
    service_day   TEXT NOT NULL CHECK (service_day IN ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sun')),
    publisher_id  TEXT REFERENCES publishers (publisher_id),  -- NULL: no conductor that day
    load_id       INTEGER REFERENCES data_loads (load_id),
    PRIMARY KEY (on_date, service_day)
) STRICT;

-- Pending (brief 4): the status shows a check-out newer than any the history holds for that map.
CREATE VIEW pending_from_status AS
SELECT s.map_number, s.check_out, s.publisher_id
FROM map_status s
WHERE s.is_out = 1
  AND s.check_out IS NOT NULL
  AND s.check_out > coalesce((SELECT max(a.check_out) FROM assignments a WHERE a.map_number = s.map_number), '');

-- Handover (Michael, 8 December 2026): the check-in is on the same day as the next check-out of the same map and
-- stream, by a different person. The map was handed to another leader mid-way, not returned: coverage counts one
-- working from the first check-out to the last check-in. Assumed, from the pattern.
ALTER TABLE assignments ADD COLUMN handover INTEGER NOT NULL DEFAULT 0 CHECK (handover IN (0, 1));

-- Problem severity (Michael, 8 December 2026): red rows are not used until fixed in Deckhand; yellow rows are used
-- with an assumption (an overlap by another person is a handover; a duplicate's copy is ignored).
ALTER TABLE history_problems ADD COLUMN severity TEXT NOT NULL DEFAULT 'red' CHECK (severity IN ('red', 'yellow'));
