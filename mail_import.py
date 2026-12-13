"""Mail-import status page: recent ingest runs, the emails that could not be
filed, and a Fetch now button. Directors and the Sysadmin only."""

from flask import Blueprint, flash, redirect, render_template, url_for

from board import parse_time

from auth import roles_required
from db import get_db

bp = Blueprint("mail_import", __name__, url_prefix="/mail-import")

IMPORT_ROLES = ("Director", "Sysadmin")
RUN_LIMIT = 20
NOT_CONFIGURED = ("Mail settings are not configured "
                  "(PZ2_MAIL_USER, PZ2_MAIL_PASSWORD).")


def local_time(text: str | None) -> str:
    """A stored UTC run timestamp shown in local time, as on the board."""
    when = parse_time(text or "")
    return when.astimezone().strftime("%Y-%m-%d %H:%M") if when else ""


def _subject(orig_txt: str | None) -> str:
    """The subject part of a stored "subject | body" text."""
    return (orig_txt or "").split(" | ", 1)[0].strip()[:200]


def recent_runs(conn) -> list:
    """The last RUN_LIMIT ingest runs, newest first."""
    return conn.execute(
        "SELECT id, started_at, finished_at, source, seen, stored, duplicates, "
        "unrecognised, skipped, unresolved, error FROM ingest_run "
        "ORDER BY id DESC LIMIT ?", (RUN_LIMIT,)).fetchall()


def totals(conn) -> dict:
    """Counts summed over every recorded run."""
    row = conn.execute(
        "SELECT COUNT(*) AS runs, COALESCE(SUM(seen), 0) AS seen, "
        "COALESCE(SUM(stored), 0) AS stored, "
        "COALESCE(SUM(duplicates), 0) AS duplicates, "
        "COALESCE(SUM(unrecognised), 0) AS unrecognised, "
        "COALESCE(SUM(skipped), 0) AS skipped, "
        "COALESCE(SUM(unresolved), 0) AS unresolved FROM ingest_run").fetchone()
    return dict(row)


def unfiled(conn) -> list[dict]:
    """Messages stored but not linked: date, subject, state. No raw mail."""
    rows = conn.execute(
        "SELECT id, date, orig_txt, parse_state FROM message "
        "WHERE parse_state IN ('unrecognised', 'unresolved') "
        "ORDER BY date DESC, id DESC LIMIT 200").fetchall()
    return [{"id": r["id"], "date": r["date"], "state": r["parse_state"],
             "subject": _subject(r["orig_txt"])} for r in rows]


@bp.route("")
@roles_required(*IMPORT_ROLES)
def status():
    """Runs, totals and unfiled messages."""
    conn = get_db()
    return render_template("mail_import.html", runs=recent_runs(conn),
                           totals=totals(conn), unfiled=unfiled(conn),
                           local_time=local_time)


@bp.route("/fetch", methods=["POST"])
@roles_required(*IMPORT_ROLES)
def fetch():
    """Run one mail import now and report its counts."""
    import ingest  # lazy: the page works before the ingest package exists

    source = ingest.default_source()
    if source is None:
        flash(NOT_CONFIGURED)
        return redirect(url_for("mail_import.status"))
    result = ingest.run_once(get_db(), source)
    if getattr(result, "error", None):
        flash(f"Mail check failed: {result.error}")
    else:
        flash(f"Mail checked: {result.seen} seen, {result.stored} stored, "
              f"{result.duplicates} duplicates, {result.unrecognised} "
              f"unrecognised, {result.skipped} skipped, "
              f"{result.unresolved} unresolved.")
    return redirect(url_for("mail_import.status"))
