"""Tax rates and invoice totals, defined once for the whole app."""

LEVY_RATE = 0.02    # Kenya tourism levy, on levy-marked lines
VAT_RATE = 0.16     # standard VAT, on lines with tax_type 'standard_16'


def line_taxes(line_net: float, levy_flag: str | None,
               tax_type: str | None) -> tuple[float, float]:
    """(levy, vat) for one line's net amount."""
    levy = line_net * LEVY_RATE if (levy_flag or "N") == "Y" else 0.0
    vat = line_net * VAT_RATE if tax_type == "standard_16" else 0.0
    return levy, vat
