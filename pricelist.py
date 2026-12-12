"""Price-List: multi-currency entry/edit, search, duplicate."""

import math

from flask import (
    Blueprint, Response, flash, jsonify, redirect, render_template, request,
    url_for
)

import fx
from auth import current_user, roles_for, roles_required
from db import get_db

bp = Blueprint("pricelist", __name__, url_prefix="/pricelist")

VIEW_ROLES = ("Chef", "Manager", "Duty Manager", "Director", "Duty Director",
              "Sysadmin")
EDIT_ROLES = ("Chef", "Director", "Duty Director", "Sysadmin")

UNITS = ["PC", "EA", "BO", "BX", "CR", "HUR", "NET", "NTE", "C62", "DAY"]
TAX_TYPES = [("no_vat", "No VAT"), ("standard_16", "Standard 16%")]
MAX_IMAGE_BYTES = 2 * 1024 * 1024


def currencies():
    return get_db().execute(
        """SELECT code, name, symbol, position, cid, xch_rate
           FROM currency WHERE is_active = 'Y' ORDER BY code""").fetchall()


def active_categories():
    return get_db().execute(
        """SELECT id, name, uom_code, tourism_levy_default
           FROM category WHERE is_active = 'Y' ORDER BY name""").fetchall()


def kes_equivalent(price, code):
    """price in `code` -> whole KES, at live-or-table rate."""
    if code == "KES":
        return int(price)
    rate, _ = fx.rate_for(code)          # units per KES
    if rate is None:
        return None
    return int(round(price / rate))


def sniff_image_type(data):
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if data.startswith(b"GIF8"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def form_values():
    v = {k: request.form.get(k, "").strip() for k in
         ("menuref", "description", "category_id", "currency",
          "unit_of_measure", "tax_type", "tourism_levy_applicable", "price")}
    v["tourism_levy_applicable"] = \
        "Y" if v["tourism_levy_applicable"] == "Y" else "N"
    if not v["currency"]:
        v["currency"] = "KES"
    return v


def validate(v, existing=None):
    errors = []
    db = get_db()
    ref = v["menuref"]
    if not ref:
        errors.append("A Menuref is required.")
    elif not (3 <= len(ref) <= 10) and not (existing and ref == existing["menuref"]):
        errors.append("The Menuref must be 3 to 10 characters.")
    if ref:
        q = "SELECT id FROM price_list WHERE menuref = ? COLLATE NOCASE"
        args = [ref]
        if existing is not None:
            q += " AND id != ?"
            args.append(existing["id"])
        if db.execute(q, args).fetchone():
            errors.append("Already used — that Menuref belongs to another item.")
    if not v["description"]:
        errors.append("A name is required.")
    if not v["category_id"]:
        errors.append("Pick a category.")
    elif db.execute("SELECT 1 FROM category WHERE id = ? AND is_active = 'Y'",
                    (v["category_id"],)).fetchone() is None:
        errors.append("Pick a category from the list.")
    if db.execute("SELECT 1 FROM currency WHERE code = ? AND is_active = 'Y'",
                  (v["currency"],)).fetchone() is None:
        errors.append("Pick a currency from the list.")
    if v["unit_of_measure"] and v["unit_of_measure"] not in UNITS:
        errors.append("Pick a unit of measure from the list.")
    if v["tax_type"] not in [t[0] for t in TAX_TYPES]:
        errors.append("Pick a tax code.")
    if not v["price"]:
        errors.append("A list price is required.")
    else:
        try:
            if int(v["price"]) < 0:
                errors.append("The price cannot be negative.")
        except ValueError:
            errors.append("The price must be a whole number (no decimals).")
    return errors


def read_upload():
    file = request.files.get("image")
    if file is None or not file.filename:
        return None, None
    data = file.read()
    if len(data) > MAX_IMAGE_BYTES:
        return None, "The image is too large — keep it under 2 MB."
    if sniff_image_type(data) is None:
        return None, "That file doesn't look like an image (PNG/JPEG/GIF/WebP)."
    return data, None


@bp.route("/")
@roles_required(*VIEW_ROLES)
def search():
    q = request.args.get("q", "").strip()
    sql = """SELECT p.id, p.menuref, p.description, p.price,
                    p.currency, p.kes_price, c.symbol, c.position
             FROM price_list p JOIN currency c ON c.code = p.currency
             WHERE p.is_active = 'Y'"""
    args = []
    if q:
        sql += """ AND (p.menuref LIKE ? COLLATE NOCASE
                   OR p.description LIKE ? COLLATE NOCASE)"""
        args = [f"%{q}%"] * 2
    sql += " ORDER BY p.id DESC"
    items = get_db().execute(sql, args).fetchall()
    can_edit = bool(set(roles_for(current_user()["id"])) & set(EDIT_ROLES))
    shown = [dict(it, price_fmt=fx.fmt(it["currency"], it["price"],
                                       it["symbol"], it["position"]))
             for it in items]
    return render_template("price_search.html", items=shown, q=q,
                           can_edit=can_edit)


def render_form(v, item_id, has_image):
    cats = active_categories()
    return render_template(
        "price_form.html", v=v, item_id=item_id, has_image=has_image,
        categories=cats, units=UNITS, tax_types=TAX_TYPES,
        currencies=currencies(),
        uom_map={str(c["id"]): c["uom_code"] for c in cats},
        levy_map={str(c["id"]): c["tourism_levy_default"] for c in cats},
        rate_map={c["code"]: c["xch_rate"] for c in currencies()})


def save_item(v, image, item_id=None):
    db = get_db()
    kes = kes_equivalent(int(v["price"]), v["currency"])
    if kes is None:
        flash(f"No exchange rate for {v['currency']} — set XchRte in the "
              "currency table.")
        return False
    if item_id is None:
        db.execute(
            """INSERT INTO price_list (menuref, description, category_id,
                   currency, price, kes_price, unit_of_measure, tax_type,
                   tourism_levy_applicable, image, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (v["menuref"], v["description"],
             v["category_id"], v["currency"], int(v["price"]), kes,
             v["unit_of_measure"] or None, v["tax_type"],
             v["tourism_levy_applicable"], image, current_user()["id"]))
    else:
        db.execute(
            """UPDATE price_list SET menuref=?, description=?,
                   category_id=?, currency=?, price=?, kes_price=?,
                   unit_of_measure=?, tax_type=?, tourism_levy_applicable=?
               WHERE id=?""",
            (v["menuref"], v["description"],
             v["category_id"], v["currency"], int(v["price"]), kes,
             v["unit_of_measure"] or None, v["tax_type"],
             v["tourism_levy_applicable"], item_id))
        if image is not None:
            db.execute("UPDATE price_list SET image=? WHERE id=?",
                       (image, item_id))
    db.commit()
    return True


@bp.route("/new", methods=["GET", "POST"])
@roles_required(*EDIT_ROLES)
def new():
    v = {"menuref": "", "description": "", "category_id": "",
         "currency": "KES", "unit_of_measure": "", "tax_type": "no_vat",
         "tourism_levy_applicable": "Y", "price": ""}
    if request.method == "POST":
        v = form_values()
        errors = validate(v)
        image, img_err = read_upload()
        if img_err:
            errors.append(img_err)
        if errors:
            for e in errors:
                flash(e)
        elif save_item(v, image):
            flash(f"Price-list item {v['menuref']} saved.")
            return redirect(url_for("pricelist.search"))
    return render_form(v, None, False)


@bp.route("/<int:item_id>/edit", methods=["GET", "POST"])
@roles_required(*EDIT_ROLES)
def edit(item_id):
    db = get_db()
    item = db.execute("SELECT * FROM price_list WHERE id = ?",
                      (item_id,)).fetchone()
    if item is None:
        flash("That price-list item no longer exists.")
        return redirect(url_for("pricelist.search"))
    if request.method == "POST":
        v = form_values()
        errors = validate(v, existing=item)
        image, img_err = read_upload()
        if img_err:
            errors.append(img_err)
        if errors:
            for e in errors:
                flash(e)
        elif save_item(v, image, item_id):
            flash(f"Price-list item {v['menuref']} updated.")
            return redirect(url_for("pricelist.search"))
        has_image = item["image"] is not None
    else:
        v = {k: ("" if item[k] is None else str(item[k])) for k in
             ("menuref", "description", "category_id", "currency",
              "unit_of_measure", "tax_type", "tourism_levy_applicable",
              "price")}
        has_image = item["image"] is not None
    return render_form(v, item_id, has_image)


@bp.route("/<int:item_id>/duplicate", methods=["POST"])
@roles_required(*EDIT_ROLES)
def duplicate(item_id):
    """Copy an item into another currency: menuref gets that currency's
    CID as its first character; price = KES price converted and rounded
    up (next 1, or next 10 for INR)."""
    db = get_db()
    item = db.execute("SELECT * FROM price_list WHERE id = ?",
                      (item_id,)).fetchone()
    if item is None:
        flash("That price-list item no longer exists.")
        return redirect(url_for("pricelist.search"))
    code = request.form.get("currency", "").strip()
    cur = db.execute(
        "SELECT * FROM currency WHERE code = ? AND is_active = 'Y'",
        (code,)).fetchone()
    if cur is None or not cur["cid"]:
        flash("Pick a currency (with a CID) to duplicate into.")
        return redirect(url_for("pricelist.edit", item_id=item_id))
    new_ref = (cur["cid"] + item["menuref"][1:])[:10]
    if db.execute("SELECT 1 FROM price_list WHERE menuref = ? COLLATE NOCASE",
                  (new_ref,)).fetchone():
        flash(f"A {code} version already exists (Menuref {new_ref}).")
        return redirect(url_for("pricelist.edit", item_id=item_id))
    if code == "KES":
        new_price = item["kes_price"]
    else:
        rate, _ = fx.rate_for(code)
        if rate is None:
            flash(f"No exchange rate for {code} — set XchRte in the "
                  "currency table.")
            return redirect(url_for("pricelist.edit", item_id=item_id))
        new_price = fx.round_up(code, item["kes_price"] * rate)
    db.execute(
        """INSERT INTO price_list (menuref, name, description, category_id,
               currency, price, kes_price, unit_of_measure, tax_type,
               tourism_levy_applicable, image, created_by)
           SELECT ?, name, description, category_id, ?, ?, kes_price,
               unit_of_measure, tax_type, tourism_levy_applicable, image, ?
           FROM price_list WHERE id = ?""",
        (new_ref, code, new_price, current_user()["id"], item_id))
    db.commit()
    new_id = db.execute("SELECT id FROM price_list WHERE menuref = ?",
                        (new_ref,)).fetchone()["id"]
    flash(f"Duplicated as {new_ref} ({code}).")
    return redirect(url_for("pricelist.edit", item_id=new_id))


@bp.route("/<int:item_id>/image")
@roles_required(*VIEW_ROLES)
def image(item_id):
    row = get_db().execute("SELECT image FROM price_list WHERE id = ?",
                           (item_id,)).fetchone()
    if row is None or row["image"] is None:
        return Response(status=404)
    return Response(row["image"], mimetype=sniff_image_type(row["image"])
                    or "application/octet-stream")


@bp.route("/menuref-exists")
@roles_required(*EDIT_ROLES)
def menuref_exists():
    ref = request.args.get("ref", "").strip()
    exclude = request.args.get("exclude", "")
    q = "SELECT id FROM price_list WHERE menuref = ? COLLATE NOCASE"
    args = [ref]
    if exclude.isdigit():
        q += " AND id != ?"
        args.append(int(exclude))
    exists = bool(ref) and get_db().execute(q, args).fetchone() is not None
    return jsonify({"exists": exists})
