-- 0003: give migrated cancellations a state_at, so mail import can treat the
-- booking's (status, state_at) as a baseline event and never reinstate a
-- cancelled booking from an older confirmation.
-- Run by migrate.py inside a transaction: no BEGIN/COMMIT here. Idempotent.

UPDATE bookings SET state_at = (
    SELECT MAX(cm.date) FROM message cm
    JOIN t_notifications cn ON cn.id = cm.t_notification_id
    WHERE cn.notification_type = 'Cancellation'
      AND cm.orig_txt LIKE '%' || bookings.confirmation_code || '%')
WHERE status = 'cancelled' AND state_at IS NULL
  AND confirmation_code IS NOT NULL
  AND EXISTS (
    SELECT 1 FROM message cm
    JOIN t_notifications cn ON cn.id = cm.t_notification_id
    WHERE cn.notification_type = 'Cancellation'
      AND cm.orig_txt LIKE '%' || bookings.confirmation_code || '%');

-- After-check: cancelled bookings still without a state_at (no matching message).
SELECT COUNT(*) FROM bookings WHERE status = 'cancelled' AND state_at IS NULL;
