"""Phase 3: invoice generation, lines entry, drafts, and approvals."""

import smtplib
from email.message import EmailMessage

from flask import (
    Blueprint, Response, abort, flash, jsonify, redirect, render_template,
    request, url_for
)

import fx
import tax
from auth import current_user, roles_for, roles_required
from config import SELLER, SMTP
from db import get_db
from pdfgen import proforma_pdf

bp = Blueprint("invoices", __name__, url_prefix="/invoices")

CLERK_ROLES = ("Invoice Clerk", "Director", "Duty Director", "Sysadmin")
APPROVER_ROLES = ("Duty Director", "Director", "Sysadmin")

# ---------------------------------------------------------------- helpers

def cur_row(code):
    return get_db().execute("SELECT * FROM currency WHERE code = ?",
                            (code,)).fetchone()


def money(code, amount):
    c = cur_row(code)
    if c is None:
        return f"{code} {amount:,.2f}"
    return fx.fmt(code, amount, c["symbol"] or code, c["position"])


def own_draft(invoice_id):
    """The draft, provided it belongs to the signed-in clerk (Sysadmin and
    Directors may open anyone's)."""
    inv = get_db().execute(
        "SELECT * FROM invoice WHERE id = ? AND status = 'draft'",
        (invoice_id,)).fetchone()
    if inv is None:
        abort(404)
    user = current_user()
    if inv["created_by"] != user["id"] and not (
            set(roles_for(user["id"])) & {"Director", "Duty Director", "Sysadmin"}):
        abort(403)
    return inv


def line_rows(invoice_id):
    return get_db().execute(
        """SELECT l.*, p.tourism_levy_applicable AS levy, p.menuref AS menuref,
                  p.currency AS item_currency, p.price AS item_price,
                  p.kes_price AS item_kes_price
           FROM invoice_lines l
           LEFT JOIN price_list p ON p.id = l.price_list_id
           WHERE l.invoice_id = ? ORDER BY l.id""",
        (invoice_id,)).fetchall()


def unit_price_for(item, inv_currency, inv_rate):
    """Quoted price when currencies match; otherwise the item's official
    KES price converted at the invoice rate, rounded up (10s for INR)."""
    if item["currency"] == inv_currency:
        return item["price"]
    if inv_currency == "KES":
        return item["kes_price"]
    return fx.round_up(inv_currency, item["kes_price"] * inv_rate)


def compute(invoice, rows):
    """Totals in the invoice currency. Levy and VAT per line, at the rates
    in tax.py (VAT is 0 while everything is no_vat)."""
    net = levy = vat = 0.0
    kes_total = 0.0
    view = []
    for r in rows:
        unit = r["currency_price"]
        line_net = r["qty"] * unit
        line_levy, line_vat = tax.line_taxes(line_net, r["levy"], r["tax_type"])
        net += line_net
        levy += line_levy
        vat += line_vat
        kes_net = r["qty"] * r["kes_price"]
        kes_levy, kes_vat = tax.line_taxes(kes_net, r["levy"], r["tax_type"])
        kes_total += kes_net + kes_levy + kes_vat
        view.append({"menuref": r["menuref"] or "", "menu_item": r["menu_item"],
                     "qty": r["qty"], "unit_price": unit,
                     "levy_flag": "Y" if line_levy else "N",
                     "line_total": line_net + line_levy + line_vat,
                     "id": r["id"]})
    return view, {"net": net, "levy": levy, "vat": vat,
                  "total": net + levy + vat, "kes_total": kes_total}


def invoice_total(inv):
    """Grand total in the invoice currency. Drafts are worked out from the
    live price list; submitted and approved invoices keep the levy and VAT
    stored at submission, so later price-list edits cannot change them
    (line prices are already snapshotted on invoice_lines)."""
    rows = line_rows(inv["id"])
    if inv["status"] == "draft":
        return compute(inv, rows)[1]["total"]
    # discount_amount is only set on historic (imported) invoices; new
    # discounts are negative-quantity lines.
    net = sum(r["qty"] * r["currency_price"] - (r["discount_amount"] or 0)
              for r in rows)
    return net + (inv["total_hospitality_tax"] or 0) + (inv["total_vat"] or 0)


def duty_directors():
    db = get_db()
    rows = db.execute(
        """SELECT u.* FROM users u
           JOIN link_user_role l ON l.user_id = u.id
           JOIN role r ON r.id = l.role_id
           WHERE r.description = 'Duty Director' AND u.deactivated_at IS NULL"""
    ).fetchall()
    if not rows:
        rows = db.execute(
            """SELECT u.* FROM users u
               JOIN link_user_role l ON l.user_id = u.id
               JOIN role r ON r.id = l.role_id
               WHERE r.description = 'Director' AND u.deactivated_at IS NULL"""
        ).fetchall()
    return rows


def email_proforma(inv_id, pdf, recipients):
    if not SMTP["host"]:
        return "no SMTP configured; approval happens in the app"
    addrs = [r["email"] for r in recipients if r["email"]]
    if not addrs:
        return "no recipient email addresses set in users table"
    try:
        msg = EmailMessage()
        msg["Subject"] = f"Pro-forma invoice ref {inv_id} awaiting approval"
        msg["From"] = SMTP["user"]
        msg["To"] = ", ".join(addrs)
        msg.set_content("A pro-forma invoice awaits approval in the PZ2 "
                        "Approvals screen. The PDF is attached.")
        msg.add_attachment(pdf, maintype="application", subtype="pdf",
                           filename=f"proforma_{inv_id}.pdf")
        with smtplib.SMTP(SMTP["host"], SMTP["port"], timeout=15) as s:
            s.starttls()
            s.login(SMTP["user"], SMTP["password"])
            s.send_message(msg)
        return "emailed to " + ", ".join(addrs)
    except Exception as exc:
        return f"email failed ({exc}); approval happens in the app"


# ------------------------------------------------------- invoice creation

@bp.route("/new")
@roles_required(*CLERK_ROLES)
def new():
    """The Invoice Generation Screen, before a guest is chosen."""
    return render_template("invoice_form.html", inv=None, guest=None,
                           lines=[], totals=None, symbol="")


@bp.route("/start", methods=["POST"])
@roles_required(*CLERK_ROLES)
def start():
    """Create the draft once a guest is chosen (lines need an invoice id)."""
    guest_id = request.form.get("guest_id", "")
    db = get_db()
    guest = db.execute("SELECT * FROM guest WHERE id = ?", (guest_id,)).fetchone()
    if guest is None:
        flash("Choose a guest first (type a name, or use Find).")
        return redirect(url_for("invoices.new"))
    currency = request.form.get("currency") or guest["preferred_currency"] or "KES"
    cur = db.execute("SELECT 1 FROM currency WHERE code = ? AND is_active='Y'",
                     (currency,)).fetchone()
    if cur is None:
        currency = "KES"
    rate, source = fx.rate_for(currency)
    if rate is None:
        flash(f"No exchange rate for {currency} - set its XchRte in the "
              "currency table, or invoice in KES.")
        return redirect(url_for("invoices.new"))
    db.execute(
        """INSERT INTO invoice (guest_id, currency, created_by, kra_pin,
               status, fx_rate, fx_source, total_vat, total_hospitality_tax)
           VALUES (?, ?, ?, ?, 'draft', ?, ?, 0, 0)""",
        (guest["id"], currency, current_user()["id"], guest["kra_pin"],
         rate, source))
    db.commit()
    inv_id = db.execute("SELECT last_insert_rowid() AS i").fetchone()["i"]
    return redirect(url_for("invoices.edit", invoice_id=inv_id))


@bp.route("/<int:invoice_id>")
@roles_required(*CLERK_ROLES)
def edit(invoice_id):
    inv = own_draft(invoice_id)
    guest = get_db().execute("SELECT * FROM guest WHERE id = ?",
                             (inv["guest_id"],)).fetchone()
    rows = line_rows(invoice_id)
    view, totals = compute(inv, rows)
    curs = get_db().execute(
        "SELECT code FROM currency WHERE is_active='Y' ORDER BY code").fetchall()
    return render_template("invoice_form.html", inv=inv, guest=guest,
                           lines=view, totals=totals, money=money,
                           currencies=curs)


@bp.route("/from-guest/<int:guest_id>")
@roles_required(*CLERK_ROLES)
def confirm_new_guest(guest_id):
    """After ADD NEW GUEST: the generation screen with this guest chosen.
    Nothing is created until the clerk presses Start (a POST to start)."""
    guest = get_db().execute("SELECT * FROM guest WHERE id = ?",
                             (guest_id,)).fetchone()
    if guest is None:
        return redirect(url_for("invoices.new"))
    return render_template("invoice_form.html", inv=None, guest=guest,
                           lines=[], totals=None, symbol="")


@bp.route("/<int:invoice_id>/currency", methods=["POST"])
@roles_required(*CLERK_ROLES)
def change_currency(invoice_id):
    """Switch the draft's currency; every line is re-priced from its
    price-list item under the new currency's rules."""
    inv = own_draft(invoice_id)
    code = request.form.get("currency", "").strip()
    db = get_db()
    if db.execute("SELECT 1 FROM currency WHERE code=? AND is_active='Y'",
                  (code,)).fetchone() is None:
        flash("Pick a currency from the list.")
        return redirect(url_for("invoices.edit", invoice_id=invoice_id))
    rate, source = fx.rate_for(code)
    if rate is None:
        flash(f"No exchange rate for {code} - set its XchRte in the "
              "currency table.")
        return redirect(url_for("invoices.edit", invoice_id=invoice_id))
    db.execute("UPDATE invoice SET currency=?, fx_rate=?, fx_source=? "
               "WHERE id=?", (code, rate, source, invoice_id))
    for r in db.execute(
            """SELECT l.id, p.currency, p.price, p.kes_price
               FROM invoice_lines l JOIN price_list p ON p.id=l.price_list_id
               WHERE l.invoice_id=?""", (invoice_id,)).fetchall():
        db.execute("UPDATE invoice_lines SET currency_price=? WHERE id=?",
                   (unit_price_for(r, code, rate), r["id"]))
    db.commit()
    flash(f"Invoice currency changed to {code}; line prices re-quoted.")
    return redirect(url_for("invoices.edit", invoice_id=invoice_id))


@bp.route("/guest-search")
@roles_required(*CLERK_ROLES)
def guest_search():
    """The Guest Search Window with select buttons."""
    q = request.args.get("q", "").strip()
    sql = "SELECT id, fullname, email, address FROM guest"
    args = []
    if q:
        sql += " WHERE fullname LIKE ? COLLATE NOCASE"
        args = [f"%{q}%"]
    sql += " ORDER BY id DESC"
    guests = get_db().execute(sql, args).fetchall()
    return render_template("invoice_guest_search.html", guests=guests, q=q)


@bp.route("/<int:invoice_id>/lines", methods=["GET", "POST"])
@roles_required(*CLERK_ROLES)
def lines(invoice_id):
    inv = own_draft(invoice_id)
    db = get_db()
    if request.method == "POST":
        menuref = request.form.get("menuref", "").strip()
        qty_raw = request.form.get("qty", "1").strip() or "1"
        item = db.execute(
            """SELECT * FROM price_list WHERE menuref = ? COLLATE NOCASE
               AND is_active = 'Y'""", (menuref,)).fetchone()
        try:
            qty = int(qty_raw)
        except ValueError:
            qty = 0
        if item is None:
            flash(f"No active price-list item has Menuref '{menuref}' - "
                  "use Find to search by description.")
        elif qty == 0:
            flash("Quantity must be a whole number (negative for a discount "
                  "line such as Courtesy Discount).")
        else:
            unit_kes = item["kes_price"]
            unit_cur = unit_price_for(item, inv["currency"], inv["fx_rate"])
            db.execute(
                """INSERT INTO invoice_lines (invoice_id, price_list_id,
                       menu_item, category_id, qty, currency_price,
                       kes_price, unit_of_measure, tax_type, discount_amount)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                (invoice_id, item["id"],
                 item["description"], item["category_id"],
                 qty, unit_cur, unit_kes, item["unit_of_measure"],
                 item["tax_type"]))
            db.commit()
        return redirect(url_for("invoices.lines", invoice_id=invoice_id))
    rows = line_rows(invoice_id)
    view, totals = compute(inv, rows)
    return render_template("invoice_lines.html", inv=inv, lines=view,
                           totals=totals, money=money)


@bp.route("/<int:invoice_id>/lines/<int:line_id>/delete", methods=["POST"])
@roles_required(*CLERK_ROLES)
def delete_line(invoice_id, line_id):
    own_draft(invoice_id)
    db = get_db()
    db.execute("DELETE FROM invoice_lines WHERE id = ? AND invoice_id = ?",
               (line_id, invoice_id))
    db.commit()
    return redirect(url_for("invoices.lines", invoice_id=invoice_id))


@bp.route("/price-search")
@roles_required(*CLERK_ROLES)
def price_search():
    q = request.args.get("q", "").strip()
    inv_id = request.args.get("invoice", "")
    sql = """SELECT id, menuref, description, price FROM price_list
             WHERE is_active = 'Y'"""
    args = []
    if q:
        sql += """ AND (menuref LIKE ? COLLATE NOCASE
                   OR description LIKE ? COLLATE NOCASE)"""
        args = [f"%{q}%"] * 2
    sql += " ORDER BY id DESC"
    items = get_db().execute(sql, args).fetchall()
    return render_template("invoice_price_search.html", items=items, q=q,
                           invoice=inv_id)


# --------------------------------------------------- save / submit / cancel

@bp.route("/<int:invoice_id>/save", methods=["POST"])
@roles_required(*CLERK_ROLES)
def save(invoice_id):
    own_draft(invoice_id)
    db = get_db()
    db.execute("UPDATE invoice SET notes = ? WHERE id = ?",
               (request.form.get("notes", "").strip() or None, invoice_id))
    db.commit()
    flash("Invoice saved as a draft - Continue invoice on the Home Screen "
          "picks it up again.")
    return redirect(url_for("home"))


@bp.route("/<int:invoice_id>/cancel", methods=["POST"])
@roles_required(*CLERK_ROLES)
def cancel(invoice_id):
    own_draft(invoice_id)
    db = get_db()
    db.execute("DELETE FROM invoice_lines WHERE invoice_id = ?", (invoice_id,))
    db.execute("DELETE FROM invoice WHERE id = ?", (invoice_id,))
    db.commit()
    flash("Invoice cancelled and its entries deleted.")
    return redirect(url_for("home"))


@bp.route("/<int:invoice_id>/submit", methods=["POST"])
@roles_required(*CLERK_ROLES)
def submit(invoice_id):
    inv = own_draft(invoice_id)
    db = get_db()
    db.execute("UPDATE invoice SET notes = ? WHERE id = ?",
               (request.form.get("notes", "").strip() or None, invoice_id))
    rows = line_rows(invoice_id)
    if not rows:
        flash("Add at least one invoice line before submitting.")
        return redirect(url_for("invoices.edit", invoice_id=invoice_id))
    inv = db.execute("SELECT * FROM invoice WHERE id = ?", (invoice_id,)).fetchone()
    guest = db.execute("SELECT * FROM guest WHERE id = ?",
                       (inv["guest_id"],)).fetchone()
    view, totals = compute(inv, rows)
    pdf = proforma_pdf(inv, guest, view, totals,
                       lambda a: money(inv["currency"], a),
                       money("KES", totals["kes_total"]))
    db.execute(
        """UPDATE invoice SET status = 'submitted',
               submitted_at = datetime('now'), invoice_document = ?,
               total_vat = ?, total_hospitality_tax = ?
           WHERE id = ?""",
        (pdf, round(totals["vat"], 2), round(totals["levy"], 2), invoice_id))
    db.commit()
    outcome = email_proforma(invoice_id, pdf, duty_directors())
    flash(f"Invoice submitted for approval ({outcome}).")
    return redirect(url_for("home"))


# ------------------------------------------------------------- drafts list

@bp.route("/drafts")
@roles_required(*CLERK_ROLES)
def drafts():
    user = current_user()
    rows = get_db().execute(
        """SELECT i.id, i.created_at, i.currency, g.fullname,
                  COUNT(l.id) AS n_lines
           FROM invoice i JOIN guest g ON g.id = i.guest_id
           LEFT JOIN invoice_lines l ON l.invoice_id = i.id
           WHERE i.status = 'draft' AND i.created_by = ?
           GROUP BY i.id ORDER BY i.id DESC""", (user["id"],)).fetchall()
    return render_template("invoice_drafts.html", drafts=rows)


def draft_count(user_id):
    return get_db().execute(
        "SELECT COUNT(*) AS n FROM invoice WHERE status='draft' AND created_by=?",
        (user_id,)).fetchone()["n"]


# -------------------------------------------------------------- approvals

@bp.route("/approvals")
@roles_required(*APPROVER_ROLES)
def approvals():
    rows = get_db().execute(
        """SELECT i.id, i.submitted_at, i.currency, i.total_vat,
                  i.total_hospitality_tax, g.fullname, u.name AS clerk
           FROM invoice i
           JOIN guest g ON g.id = i.guest_id
           JOIN users u ON u.id = i.created_by
           WHERE i.status = 'submitted'
           ORDER BY i.submitted_at""").fetchall()
    return render_template("approvals.html", rows=rows)


@bp.route("/<int:invoice_id>/document")
@roles_required(*CLERK_ROLES)
def document(invoice_id):
    row = get_db().execute(
        "SELECT invoice_document, created_by FROM invoice WHERE id = ?",
        (invoice_id,)).fetchone()
    if row is None or row["invoice_document"] is None:
        abort(404)
    user = current_user()
    if (row["created_by"] != user["id"]
            and not set(roles_for(user["id"])) & set(APPROVER_ROLES)):
        abort(403)
    return Response(row["invoice_document"], mimetype="application/pdf")


@bp.route("/<int:invoice_id>/approve", methods=["POST"])
@roles_required(*APPROVER_ROLES)
def approve(invoice_id):
    db = get_db()
    inv = db.execute(
        "SELECT * FROM invoice WHERE id = ? AND status = 'submitted'",
        (invoice_id,)).fetchone()
    if inv is None:
        abort(404)
    if inv["created_by"] == current_user()["id"]:
        flash("You raised this invoice, so someone else must approve it.")
        return redirect(url_for("invoices.approvals"))
    number = request.form.get("number", "").strip()
    if not number.isdigit():
        flash("Enter the numeric invoice number issued by eTIMS.")
        return redirect(url_for("invoices.approvals"))
    if db.execute("SELECT 1 FROM invoice WHERE number = ?",
                  (int(number),)).fetchone():
        flash(f"Invoice number {number} is already used.")
        return redirect(url_for("invoices.approvals"))
    official = request.files.get("official_pdf")
    doc = official.read() if official and official.filename else None
    if doc is not None and not doc.startswith(b"%PDF"):
        flash("The official invoice upload doesn't look like a PDF.")
        return redirect(url_for("invoices.approvals"))
    db.execute(
        """UPDATE invoice SET status = 'approved', number = ?,
               approved_by = ?, approved_at = datetime('now'),
               invoice_document = COALESCE(?, invoice_document)
           WHERE id = ?""",
        (int(number), current_user()["id"], doc, invoice_id))
    db.commit()
    flash(f"Invoice {number} approved.")
    return redirect(url_for("invoices.approvals"))
