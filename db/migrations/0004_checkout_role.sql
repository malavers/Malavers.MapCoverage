-- A check-out made to a role title instead of a person (decisions log, role titles): the role's code from
-- core/roles.py ('co': CO visit work). Set by the history import from the Names to match choices; publisher_id stays
-- NULL on these rows. No CHECK, so a new role needs no migration.
ALTER TABLE assignments ADD COLUMN checkout_role TEXT;
