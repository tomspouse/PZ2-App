"""Phase 2: Guest entry/edit, search, and the per-guest windows."""

from flask import (
    Blueprint, flash, redirect, render_template, request, url_for
)

from auth import roles_required
from db import get_db
from invoices import invoice_total

bp = Blueprint("guests", __name__, url_prefix="/guests")

GUEST_ROLES = ("Invoice Clerk", "Director", "Sysadmin")

# Mirrors the CHECK constraint on guest.preferred_language.
LANGUAGES = ["English", "German", "French", "Dutch", "Swedish", "Danish",
             "Norwegian", "Spanish", "Italian", "Arabic", "Swahili", "Unknown"]

# Suggestions for the nationality box (free text in the schema).
NATIONALITIES = ["Kenyan", "British", "German", "French", "Dutch", "Swedish",
                 "Danish", "Norwegian", "Spanish", "Italian", "American",
                 "Canadian", "Australian", "Indian", "Emirati", "Polish",
                 "Finnish", "Swiss", "Austrian", "Belgian", "South African"]


def active_currencies():
    return get_db().execute(
        "SELECT code FROM currency WHERE is_active = 'Y' ORDER BY code"
    ).fetchall()


def form_values():
    """Collect and tidy the guest form fields."""
    v = {k: request.form.get(k, "").strip() for k in
         ("fullname", "area_code", "phone", "email", "address", "nationality",
          "preferred_language", "preferred_currency", "kra_pin", "notes")}
    if not v["preferred_language"]:
        v["preferred_language"] = "Unknown"
    return v


def is_unknown(value):
    return value.strip().lower() == "unknown"


def stored_contact(value):
    """'unknown' (any capitalisation) is stored as NULL, so any number of
    Airbnb-only guests can coexist without tripping the email UNIQUE rule."""
    return None if is_unknown(value) else value


def shown_contact(value):
    """NULL in the database appears as 'unknown' on the form."""
    return "unknown" if value is None or value == "" else value


def validate(v, exclude_id=None):
    """Spec rule: name, phone and email are mandatory; email must be unique."""
    errors = []
    if not v["fullname"]:
        errors.append("The guest's full name is required.")
    if not v["phone"]:
        errors.append("A phone number is required — type unknown if you "
                      "don't have one.")
    if not v["email"]:
        errors.append("An email address is required — type unknown if you "
                      "don't have one.")
    if v["preferred_language"] not in LANGUAGES:
        errors.append("Pick a language from the list.")
    if v["email"] and not is_unknown(v["email"]):
        q = "SELECT id FROM guest WHERE email = ? COLLATE NOCASE"
        args = [v["email"]]
        if exclude_id is not None:
            q += " AND id != ?"
            args.append(exclude_id)
        if get_db().execute(q, args).fetchone():
            errors.append("A guest with that email already exists.")
    if v["preferred_currency"]:
        row = get_db().execute(
            "SELECT 1 FROM currency WHERE code = ? AND is_active = 'Y'",
            (v["preferred_currency"],),
        ).fetchone()
        if row is None:
            errors.append("Pick a currency from the list.")
    return errors


@bp.route("/")
@roles_required(*GUEST_ROLES)
def search():
    q = request.args.get("q", "").strip()
    sort = request.args.get("sort", "newest")
    if sort not in ("newest", "alpha"):
        sort = "newest"
    sql = """SELECT id, fullname, email, address FROM guest"""
    args = []
    if q:
        sql += """ WHERE fullname LIKE ? COLLATE NOCASE
                   OR email LIKE ? COLLATE NOCASE
                   OR address LIKE ? COLLATE NOCASE"""
        like = f"%{q}%"
        args = [like, like, like]
    sql += (" ORDER BY fullname COLLATE NOCASE ASC" if sort == "alpha"
            else " ORDER BY id DESC")
    guests = get_db().execute(sql, args).fetchall()
    return render_template("guest_search.html", guests=guests, q=q, sort=sort)


@bp.route("/new", methods=["GET", "POST"])
@roles_required(*GUEST_ROLES)
def new():
    v = {k: "" for k in ("fullname", "area_code", "phone", "email", "address",
                         "nationality", "preferred_language",
                         "preferred_currency", "kra_pin", "notes")}
    v["preferred_language"] = "Unknown"
    v["phone"] = "unknown"      # Airbnb-only guests are the norm:
    v["email"] = "unknown"      # both contact fields default to unknown
    if request.method == "POST":
        v = form_values()
        errors = validate(v)
        if errors:
            for e in errors:
                flash(e)
        else:
            get_db().execute(
                """INSERT INTO guest (fullname, area_code, phone, email, address,
                       nationality, preferred_language, preferred_currency,
                       kra_pin, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (v["fullname"], v["area_code"] or None, stored_contact(v["phone"]),
                 stored_contact(v["email"]), v["address"] or None,
                 v["nationality"] or None, v["preferred_language"],
                 v["preferred_currency"] or None, v["kra_pin"] or None,
                 v["notes"] or None),
            )
            get_db().commit()
            flash(f"Guest {v['fullname']} saved.")
            if request.args.get("next") == "invoice":
                gid = get_db().execute("SELECT last_insert_rowid() AS i").fetchone()["i"]
                return redirect(url_for("invoices.confirm_new_guest", guest_id=gid))
            return redirect(url_for("guests.search"))
    return render_template("guest_form.html", v=v, guest_id=None,
                           languages=LANGUAGES, nationalities=NATIONALITIES,
                           currencies=active_currencies())


@bp.route("/<int:guest_id>/edit", methods=["GET", "POST"])
@roles_required(*GUEST_ROLES)
def edit(guest_id):
    db = get_db()
    guest = db.execute("SELECT * FROM guest WHERE id = ?", (guest_id,)).fetchone()
    if guest is None:
        flash("That guest no longer exists.")
        return redirect(url_for("guests.search"))
    if request.method == "POST":
        v = form_values()
        errors = validate(v, exclude_id=guest_id)
        if errors:
            for e in errors:
                flash(e)
        else:
            db.execute(
                """UPDATE guest SET fullname=?, area_code=?, phone=?, email=?, address=?,
                       nationality=?, preferred_language=?, preferred_currency=?,
                       kra_pin=?, notes=?
                   WHERE id=?""",
                (v["fullname"], v["area_code"] or None, stored_contact(v["phone"]),
                 stored_contact(v["email"]), v["address"] or None,
                 v["nationality"] or None, v["preferred_language"],
                 v["preferred_currency"] or None, v["kra_pin"] or None,
                 v["notes"] or None, guest_id),
            )
            db.commit()
            flash(f"Guest {v['fullname']} updated.")
            return redirect(url_for("guests.search"))
    else:
        v = {k: (guest[k] or "") for k in
             ("fullname", "area_code", "phone", "email", "address", "nationality",
              "preferred_language", "preferred_currency", "kra_pin", "notes")}
        v["phone"] = shown_contact(guest["phone"])
        v["email"] = shown_contact(guest["email"])
    return render_template("guest_form.html", v=v, guest_id=guest_id,
                           languages=LANGUAGES, nationalities=NATIONALITIES,
                           currencies=active_currencies())


@bp.route("/<int:guest_id>/invoices")
@roles_required(*GUEST_ROLES)
def invoices(guest_id):
    db = get_db()
    guest = db.execute("SELECT * FROM guest WHERE id = ?", (guest_id,)).fetchone()
    if guest is None:
        flash("That guest no longer exists.")
        return redirect(url_for("guests.search"))
    found = db.execute(
        """SELECT * FROM invoice WHERE guest_id = ?
           ORDER BY invoice_date DESC, id DESC""",
        (guest_id,),
    ).fetchall()
    # Same grand total as the invoice itself, levy and VAT included.
    rows = [{"number": i["number"], "invoice_date": i["invoice_date"],
             "currency": i["currency"], "total": invoice_total(i)}
            for i in found]
    return render_template("guest_related.html", guest=guest, kind="invoices",
                           rows=rows)


@bp.route("/<int:guest_id>/messages")
@roles_required(*GUEST_ROLES)
def messages(guest_id):
    guest = get_db().execute(
        "SELECT * FROM guest WHERE id = ?", (guest_id,)
    ).fetchone()
    if guest is None:
        flash("That guest no longer exists.")
        return redirect(url_for("guests.search"))
    rows = get_db().execute(
        """SELECT date, direction, channel, orig_txt FROM message
           WHERE guest_id = ? ORDER BY date DESC, id DESC""",
        (guest_id,)).fetchall()
    return render_template("guest_related.html", guest=guest, kind="messages",
                           rows=rows)


@bp.route("/<int:guest_id>/notes")
@roles_required(*GUEST_ROLES)
def notes(guest_id):
    guest = get_db().execute(
        "SELECT * FROM guest WHERE id = ?", (guest_id,)
    ).fetchone()
    if guest is None:
        flash("That guest no longer exists.")
        return redirect(url_for("guests.search"))
    return render_template("guest_related.html", guest=guest, kind="notes",
                           rows=[])
