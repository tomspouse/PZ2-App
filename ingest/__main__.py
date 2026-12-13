"""CLI: python -m ingest fetch | watch | import | reprocess | calibrate."""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
import time
from collections import Counter
from typing import Callable

from . import EmlDirSource, EventSource, default_source, run_once, store
from . import airbnb

_NO_SOURCE = ("Mail settings are not set: export PZ2_MAIL_USER and "
              "PZ2_MAIL_PASSWORD (a Gmail app password).")


def _connect() -> sqlite3.Connection:
    import db
    conn = sqlite3.connect(db.DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _fmt(res) -> str:
    return (f"seen {res.seen}, stored {res.stored}, duplicates {res.duplicates}, "
            f"unrecognised {res.unrecognised}, skipped {res.skipped}, "
            f"unresolved {res.unresolved}" + (f", ERROR {res.error}" if res.error else ""))


def mask_subject(subject: str) -> str:
    """Subject shape with every capitalised word and number masked to X."""
    toks = re.findall(r"[A-Za-z0-9'’]+|[^\sA-Za-z0-9]", subject)
    return " ".join("X" if t[0].isupper() or t[0].isdigit() else t for t in toks)


def calibrate(path: str) -> None:
    """Print counts by kind and masked subject shapes; stores nothing."""
    import email
    import email.policy
    kinds: Counter = Counter()
    shapes: Counter = Counter()
    skipped = 0
    for fn in sorted(os.listdir(path)):
        if not fn.lower().endswith(".eml"):
            continue
        with open(os.path.join(path, fn), "rb") as f:
            raw = f.read()
        ev = airbnb.parse_email(raw)
        if ev is None:
            skipped += 1
            continue
        kinds[ev.kind] += 1
        if ev.kind == "unrecognised":
            try:
                subj = str(email.message_from_bytes(raw, policy=email.policy.default)
                           .get("Subject") or "")
            except Exception:
                subj = ""
            shapes[mask_subject(subj)] += 1
    print("Counts by kind:")
    for k in sorted(kinds):
        print(f"  {k}: {kinds[k]}")
    print(f"  not from Airbnb (skipped): {skipped}")
    print("Unrecognised subject shapes (capitalised words and numbers masked):")
    for s, n in shapes.most_common():
        print(f"  {n} x {s}")


def main(argv: list[str] | None = None, *, source: EventSource | None = None,
         sleep: Callable[[float], None] = time.sleep,
         connect: Callable[[], sqlite3.Connection] = _connect) -> int:
    """Run the CLI; returns the exit code. ``source``/``sleep``/``connect``
    are injection points for tests."""
    p = argparse.ArgumentParser(prog="python -m ingest")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fetch", help="read the mailbox once")
    w = sub.add_parser("watch", help="poll the mailbox repeatedly")
    w.add_argument("--every", type=int,
                   default=int(os.environ.get("PZ2_MAIL_EVERY") or 300))
    w.add_argument("--max-cycles", type=int, default=None)
    i = sub.add_parser("import", help="import a folder of .eml files")
    i.add_argument("dir")
    i.add_argument("--dry-run", action="store_true")
    r = sub.add_parser("reprocess", help="re-parse stored emails")
    g = r.add_mutually_exclusive_group()
    g.add_argument("--unrecognised", action="store_true")
    g.add_argument("--all", action="store_true")
    c = sub.add_parser("calibrate", help="counts and masked subject shapes only")
    c.add_argument("dir")
    a = p.parse_args(argv)

    try:
        if a.cmd == "calibrate":
            calibrate(a.dir)
            return 0
        if a.cmd == "import" and a.dir and a.dry_run:
            src = EmlDirSource(a.dir)
            kinds = Counter(ev.kind for ev in src.events())
            print("Dry run (nothing written): " + ", ".join(
                f"{k} {n}" for k, n in sorted(kinds.items())) + f", skipped {src.skipped}")
            return 0
        if a.cmd == "import":
            res = run_once(connect(), EmlDirSource(a.dir))
            print(_fmt(res))
            return 1 if res.error else 0
        if a.cmd == "reprocess":
            out = store.reprocess(connect(), only_unrecognised=not a.all)
            print(", ".join(f"{k} {v}" for k, v in out.items()))
            return 0
        src = source or default_source()
        if src is None:
            print(_NO_SOURCE, file=sys.stderr)
            return 2
        conn = connect()
        if a.cmd == "fetch":
            res = run_once(conn, src)
            print(_fmt(res))
            return 1 if res.error else 0
        cycle = 0
        while a.max_cycles is None or cycle < a.max_cycles:
            if cycle:
                sleep(a.every)
            cycle += 1
            try:
                print(f"[cycle {cycle}] " + _fmt(run_once(conn, src)), flush=True)
            except Exception as e:  # a failed poll is retried next cycle
                print(f"[cycle {cycle}] poll failed: {e}", flush=True)
        return 0
    except (OSError, sqlite3.Error) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
