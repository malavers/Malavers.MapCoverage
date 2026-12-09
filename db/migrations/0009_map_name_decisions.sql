-- Review card 2.5 (decisions log 2026-12-09): map-name flags are decided noted / not_typo, keyed
-- map_name|<number>|<name>. SQLite cannot change a CHECK, so the table is rebuilt with the wider list.
CREATE TABLE row_decisions_new (
    problem_key  TEXT PRIMARY KEY,
    decision     TEXT NOT NULL
                 CHECK (decision IN ('accept', 'keep_both', 'keep_as_entered', 'exclude', 'noted', 'not_typo')),
    decided_on   TEXT NOT NULL
) STRICT;
INSERT INTO row_decisions_new (problem_key, decision, decided_on) SELECT problem_key, decision, decided_on FROM row_decisions;
DROP TABLE row_decisions;
ALTER TABLE row_decisions_new RENAME TO row_decisions;
