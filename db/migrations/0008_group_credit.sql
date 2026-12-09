-- Which service groups a check-out counts for (decisions log 2026-12-09): the groups the person was a leader of while
-- the map was held (weekday or Sunday leader in the schedule; Saturday overseer, servant or assistant). Always assumed.
-- led_groups: group_keys, comma-separated in label order ("FRI,SAT-2"); NULL when none.
-- group_credit: one, shared (several groups; shown with their names), non_leader (an anomaly to flag for Michael and
-- note in reports), unknown (before group records, or no person on the row).
ALTER TABLE assignments ADD COLUMN led_groups TEXT;
ALTER TABLE assignments ADD COLUMN group_credit TEXT CHECK (group_credit IN ('one', 'shared', 'non_leader', 'unknown'));
