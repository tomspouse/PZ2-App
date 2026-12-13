-- 0003: durable baseline for migrated cancellations. state_baseline = 1 marks a
-- booking whose (status, state_at) is a baseline event, not derived from mail;
-- mail import overrides it only with a status event strictly newer than state_at.
-- Unknown cancellation times: a date-only message date 'YYYY-MM-DD' becomes
-- 'YYYY-MM-DD 23:59:59' (a same-day confirmation never reinstates it, a later
-- day's does); any other value is normalised to 'YYYY-MM-DD HH:MM:SS'.
-- Run by migrate.py inside a transaction (no BEGIN/COMMIT here); the runner
-- records it once, which is why ADD COLUMN needs no IF NOT EXISTS.

ALTER TABLE bookings ADD COLUMN state_baseline INTEGER NOT NULL DEFAULT 0;

UPDATE bookings SET
  state_at = (
    SELECT CASE WHEN length(MAX(cm.date)) = 10 THEN MAX(cm.date) || ' 23:59:59'
                ELSE substr(replace(MAX(cm.date), 'T', ' '), 1, 19) END
    FROM message cm
    JOIN t_notifications cn ON cn.id = cm.t_notification_id
    WHERE cn.notification_type = 'Cancellation'
      AND cm.orig_txt LIKE '%' || bookings.confirmation_code || '%'),
  state_baseline = 1
WHERE status = 'cancelled' AND state_at IS NULL
  AND confirmation_code IS NOT NULL
  AND EXISTS (
    SELECT 1 FROM message cm
    JOIN t_notifications cn ON cn.id = cm.t_notification_id
    WHERE cn.notification_type = 'Cancellation'
      AND cm.orig_txt LIKE '%' || bookings.confirmation_code || '%');

-- After-check: cancelled bookings still without a state_at (no matching message).
SELECT COUNT(*) FROM bookings WHERE status = 'cancelled' AND state_at IS NULL;
