-- Phase 4 migration (Home Screen to-do list) — run ONCE:
--
--     cp ~/IMS_dev/data/pz2_ims.sqlite3 ~/IMS_dev/data/pz2_ims_backup_$(date +%Y%m%d).sqlite3
--     sqlite3 ~/IMS_dev/data/pz2_ims.sqlite3 < migration_phase4_todo.sql
--
-- What it does:
--   1. Adds the todo table: hand-typed tasks shown on the Home Screen,
--      merged with the automatic tasks the app works out from the data.
--      priority High/Normal/Low; assigned_to and due_date are optional;
--      a task is "done" once done_at is set (rows are never deleted, so
--      a mistaken "Done" can be undone).
-- No existing table is changed. Running it twice is harmless
-- (CREATE ... IF NOT EXISTS).

PRAGMA foreign_keys = ON;
BEGIN TRANSACTION;

CREATE TABLE IF NOT EXISTS todo (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  title       TEXT NOT NULL CHECK (length(trim(title)) > 0),
  priority    TEXT NOT NULL DEFAULT 'Normal'
                CHECK (priority IN ('High','Normal','Low')),
  assigned_to INTEGER REFERENCES users(id),     -- NULL = anyone
  due_date    TEXT,                             -- YYYY-MM-DD, optional
  created_by  INTEGER NOT NULL REFERENCES users(id),
  created_at  TEXT NOT NULL DEFAULT (datetime('now')),
  done_at     TEXT,                             -- NULL while open
  done_by     INTEGER REFERENCES users(id)
);

CREATE INDEX IF NOT EXISTS idx_todo_open ON todo (done_at, priority, due_date);

COMMIT;

-- After-check: the table exists and is empty on first run.
SELECT 'todo rows: ' || COUNT(*) FROM todo;
PRAGMA foreign_key_check;
