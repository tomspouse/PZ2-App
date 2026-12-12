"""Pro-forma invoice PDF, laid out to resemble an eTIMS invoice."""

from fpdf import FPDF

from config import SELLER

SAFE = {"\u20ac": "EUR ", "\u20b9": "Rs "}


def _safe(s):
    for k, v in SAFE.items():
        s = s.replace(k, v)
    return s


def proforma_pdf(inv, guest, lines, totals, m, kes_total_fmt):
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    pdf.set_fill_color(179, 84, 62)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 9, "PRO-FORMA  -  NOT A TAX INVOICE", fill=True,
             align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 8, SELLER["name"], new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    for line in (SELLER["address"], f"Tel: {SELLER['phone']}   {SELLER['email']}",
                 f"Seller KRA PIN: {SELLER['kra_pin']}"):
        pdf.cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(0, 6, f"Pro-forma invoice (internal ref {inv['id']})",
             new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, f"Date: {inv['invoice_date']}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, f"Customer: {guest['fullname']}", new_x="LMARGIN", new_y="NEXT")
    if guest["kra_pin"]:
        pdf.cell(0, 5, f"Customer KRA PIN: {guest['kra_pin']}",
                 new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, f"Currency: {inv['currency']}"
             + (f"   (rate used: 1 KES = {inv['fx_rate']:.6f} {inv['currency']},"
                f" {inv['fx_source']})" if inv["currency"] != "KES" else ""),
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    widths = (24, 76, 14, 24, 14, 28)
    heads = ("Menuref", "Item", "Qty", "Unit price", "Levy", "Total")
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(232, 226, 212)
    for w, h in zip(widths, heads):
        pdf.cell(w, 7, h, border=1, fill=True, align="C")
    pdf.ln()
    pdf.set_font("Helvetica", "", 9)
    for ln in lines:
        cells = (ln["menuref"] or "", _safe(ln["menu_item"][:48]), str(ln["qty"]),
                 _safe(m(ln["unit_price"])), ln["levy_flag"],
                 _safe(m(ln["line_total"])))
        aligns = ("L", "L", "R", "R", "C", "R")
        for w, c, a in zip(widths, cells, aligns):
            pdf.cell(w, 7, c, border=1, align=a)
        pdf.ln()

    pdf.ln(3)
    pdf.set_font("Helvetica", "", 10)
    for label, val in (("Total net", totals["net"]),
                       ("Tourism levy (2%)", totals["levy"]),
                       ("VAT", totals["vat"])):
        pdf.cell(152, 6, label, align="R")
        pdf.cell(28, 6, _safe(m(val)), align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(152, 8, "TOTAL", align="R")
    pdf.cell(28, 8, _safe(m(totals["total"])), align="R",
             new_x="LMARGIN", new_y="NEXT")
    if inv["currency"] != "KES":
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(152, 6, "Official total for KRA eTIMS (KES)", align="R")
        pdf.cell(28, 6, kes_total_fmt, align="R",
                 new_x="LMARGIN", new_y="NEXT")

    if inv["notes"]:
        pdf.ln(4)
        pdf.set_font("Helvetica", "I", 9)
        pdf.multi_cell(0, 5, "Notes: " + inv["notes"])

    pdf.ln(6)
    pdf.set_font("Helvetica", "I", 8)
    pdf.multi_cell(0, 4, "This document is a pro-forma prepared for internal "
                   "approval. The official tax invoice is issued through KRA "
                   "eTIMS and carries its own invoice number and QR code.")
    return bytes(pdf.output())
