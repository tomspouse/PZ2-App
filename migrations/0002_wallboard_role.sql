-- 0002: the Wallboard role, held by the kitchen screen's kiosk user.
-- Run by migrate.py inside a transaction: no BEGIN/COMMIT here.

INSERT INTO role (description)
SELECT 'Wallboard'
WHERE NOT EXISTS (SELECT 1 FROM role WHERE description = 'Wallboard');

-- After-check: should list the role.
SELECT id, description FROM role WHERE description = 'Wallboard';
