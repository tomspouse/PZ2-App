-- 0004: a durable flag for migrated cancellations. state_baseline = 1 marks a
-- booking whose (status, state_at) is a baseline, not derived from mail; mail
-- import overrides it only with a status event strictly newer than state_at.
-- Applies to databases that ran 0003 (which may have set a raw state_at) and to
-- fresh ones alike: state_at is recomputed here for every flagged booking.
-- Unknown cancellation times: a date-only message date 'YYYY-MM-DD' becomes
-- 'YYYY-MM-DD 23:59:59' (a same-day confirmation never reinstates it); any
-- other value is converted to UTC 'YYYY-MM-DD HH:MM:SS' (datetime() applies
-- a +hh:mm / -hh:mm offset).
-- Run by migrate.py inside a transaction (no BEGIN/COMMIT here). IF NOT EXISTS
-- (provided by migrate.py) covers a database that got the column from the
-- short-lived version of 0003 that added it.

ALTER TABLE bookings ADD COLUMN IF NOT EXISTS state_baseline INTEGER NOT NULL DEFAULT 0;

UPDATE bookings SET
  state_at = (
    SELECT MAX(CASE WHEN length(cm.date) = 10 THEN cm.date || ' 23:59:59'
                    ELSE datetime(cm.date) END)
    FROM message cm
    JOIN t_notifications cn ON cn.id = cm.t_notification_id
    WHERE cn.notification_type = 'Cancellation'
      AND cm.orig_txt LIKE '%' || bookings.confirmation_code || '%'),
  state_baseline = 1
WHERE status = 'cancelled'
  AND COALESCE(source, 'manual') <> 'airbnb_email'
  AND confirmation_code IS NOT NULL
  AND EXISTS (
    SELECT 1 FROM message cm
    JOIN t_notifications cn ON cn.id = cm.t_notification_id
    WHERE cn.notification_type = 'Cancellation'
      AND cm.orig_txt LIKE '%' || bookings.confirmation_code || '%');

-- After-check: migrated cancellations now flagged as baselines.
SELECT COUNT(*) FROM bookings WHERE state_baseline = 1;
