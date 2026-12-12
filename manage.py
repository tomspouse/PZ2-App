"""Admin commands for PZ2, run from Terminal.

    python3 manage.py set-password <name>

Sets (or resets) a user's password. This is how a new user gets their
first password: the login screen no longer lets anyone claim an account
that has none.
"""

import getpass
import os
import sqlite3
import sys

from werkzeug.security import generate_password_hash

import db

MIN_PASSWORD_LENGTH = 8


def set_password(name: str, password: str, db_path: str = db.DB_PATH) -> None:
    """Store a hash of password for the active user called name."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Database not found at {db_path}")
    conn = sqlite3.connect(db_path)
    try:
        cur = conn.execute(
            "UPDATE users SET password_hash = ? "
            "WHERE name = ? COLLATE NOCASE AND deactivated_at IS NULL",
            (generate_password_hash(password), name.strip()))
        if cur.rowcount != 1:
            raise LookupError(f"No active user called {name!r}.")
        conn.commit()
    finally:
        conn.close()


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] != "set-password":
        print(__doc__.strip())
        return 2
    name = argv[2]
    pw1 = getpass.getpass(f"New password for {name}: ")
    pw2 = getpass.getpass("Same password again: ")
    if pw1 != pw2:
        print("The two passwords don't match.")
        return 1
    try:
        set_password(name, pw1)
    except (ValueError, LookupError, FileNotFoundError) as exc:
        print(exc)
        return 1
    print(f"Password set for {name}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
