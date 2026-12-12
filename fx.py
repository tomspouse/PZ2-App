"""Exchange rates.

The currency table's xch_rate is KES per 1 unit (John's XchRte) and is
the always-available fallback. When the internet allows, a free live
source refreshes it. rate_for() returns units-of-currency per 1 KES
(what invoice.fx_rate stores), plus the source used.
"""

import datetime as dt
import json
import urllib.request

from db import get_db

LIVE_URL = "https://open.er-api.com/v6/latest/KES"
_cache = {"day": None, "rates": None}


def _live_rates():
    today = dt.date.today().isoformat()
    if _cache["day"] == today:
        return _cache["rates"]
    try:
        with urllib.request.urlopen(LIVE_URL, timeout=6) as r:
            data = json.load(r)
        rates = data.get("rates") or {}
        if data.get("result") == "success" and rates:
            _cache.update(day=today, rates=rates)
            return rates
    except Exception:
        pass
    _cache.update(day=today, rates=None)
    return None


def rate_for(code):
    """(units per 1 KES, source) — or (None, None) if unobtainable."""
    if code == "KES":
        return 1.0, "kes"
    db = get_db()
    rates = _live_rates()
    if rates and code in rates and rates[code]:
        per_kes = float(rates[code])
        db.execute(
            "UPDATE currency SET xch_rate = ?, rate_updated_at = datetime('now') "
            "WHERE code = ?", (1.0 / per_kes, code))
        db.commit()
        return per_kes, "live"
    row = db.execute("SELECT xch_rate FROM currency WHERE code = ?",
                     (code,)).fetchone()
    if row and row["xch_rate"]:
        return 1.0 / float(row["xch_rate"]), "table"
    return None, None


def round_up(code, amount):
    """John's rounding: INR up to the next 10; everything else up to the
    next whole unit. Negative amounts (discount lines) mirror that."""
    import math
    step = 10 if code == "INR" else 1
    if amount >= 0:
        return int(math.ceil(amount / step)) * step
    return -int(math.ceil(-amount / step)) * step


def fmt(code, amount, symbol, position):
    """£10 / $104 / 1,200/- style: whole numbers without decimals."""
    if amount == int(amount):
        num = f"{int(amount):,}"
    else:
        num = f"{amount:,.2f}"
    if position == "after":
        return f"{num}{symbol}"
    return f"{symbol}{num}"
