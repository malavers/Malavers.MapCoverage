-- A Saturday group's leaders, from the groups page role tags (decisions log 2026-12-09): overseer, servant (leads a
-- group that has no overseer) or assistant. NULL: an ordinary member. A role change is a new dated membership row.
ALTER TABLE group_membership ADD COLUMN group_role TEXT CHECK (group_role IN ('overseer', 'servant', 'assistant'));
