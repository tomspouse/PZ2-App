"""Exchange rates.

The currency table's xch_rate is KES per 1 unit (John's XchRte) and is
the always-available fallback. When the internet allows, a free live
source refreshes it. rate_for() returns units-of-currency per 1 KES
(what invoice.fx_rate stores), plus the source used.
"""

import datetime as dt
import json
import os
import urllib.request

from db import get_db

LIVE_URL = "https://open.er-api.com/v6/latest/KES"
RETRY_AFTER_FAILURE = dt.timedelta(minutes=30)
_cache = {"day": None, "rates": None, "failed_at": None}


def live_enabled() -> bool:
    """PZ2_FX_LIVE=0 switches live fetching off (tests, offline demos)."""
    return os.environ.get("PZ2_FX_LIVE", "1") != "0"


def _live_rates():
    """Today's live rates, or None. A success is kept for the day; a
    failure is retried after RETRY_AFTER_FAILURE rather than giving up
    on live rates for the rest of the day."""
    if not live_enabled():
        return None
    now = dt.datetime.now()
    today = now.date().isoformat()
    if _cache["day"] == today and _cache["rates"]:
        return _cache["rates"]
    if _cache["failed_at"] and now - _cache["failed_at"] < RETRY_AFTER_FAILURE:
        return None
    try:
        with urllib.request.urlopen(LIVE_URL, timeout=6) as r:
            data = json.load(r)
        rates = data.get("rates") or {}
        if data.get("result") == "success" and rates:
            _cache.update(day=today, rates=rates, failed_at=None)
            return rates
    except Exception:
        pass
    _cache.update(failed_at=now)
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
