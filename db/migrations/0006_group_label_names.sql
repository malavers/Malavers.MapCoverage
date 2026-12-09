-- Group labels in the standard form "Group: <name>" (decisions log 2026-12-09): "Group: 1" for Saturday numbered
-- groups, "Group: Wednesday" for the schedule groups.
UPDATE group_labels SET label = 'Group: Monday'    WHERE group_key = 'MON';
UPDATE group_labels SET label = 'Group: Tuesday'   WHERE group_key = 'TUE';
UPDATE group_labels SET label = 'Group: Wednesday' WHERE group_key = 'WED';
UPDATE group_labels SET label = 'Group: Thursday'  WHERE group_key = 'THU';
UPDATE group_labels SET label = 'Group: Friday'    WHERE group_key = 'FRI';
UPDATE group_labels SET label = 'Group: Sunday'    WHERE group_key = 'SUN';
UPDATE group_labels SET label = 'Group: ' || substr(group_key, 5), short_label = 'G' || substr(group_key, 5)
 WHERE group_key LIKE 'SAT-%';
