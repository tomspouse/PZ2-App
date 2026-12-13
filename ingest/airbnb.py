"""Airbnb email -> ReservationEvent.

Table-driven so calibration against real mail is a small change: edit
``SUBJECT_RULES`` (subject shape -> event kind, with optional named groups
code, guest, listing, dates) and ``FIELD_LABELS`` (body label -> field).
Nothing here raises on bad input: an email that cannot be understood
becomes an 'unrecognised' event, and non-Airbnb mail returns None.
"""
from __future__ import annotations

import email
import email.policy
import email.utils
import hashlib
import os
import re
from datetime import datetime, timezone

from .sources import EPOCH, ReservationEvent

AIRBNB_DOMAIN = "airbnb.com"
CODE = r"HM[A-Z0-9]{8}"
CODE_RE = re.compile(r"\b" + CODE + r"\b")
_DATE = r"[A-Z][a-z]{2,8}\.? \d{1,2}(?:, \d{4})?"
DATES = _DATE + r"\s*[-–]\s*(?:[A-Z][a-z]{2,8}\.? )?\d{1,2}(?:, \d{4})?"

# First match wins. (kind, subject pattern)
SUBJECT_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("cancelled", re.compile(
        r"^(?:Canceled|Cancelled):\s*Reservation\s+(?P<code>" + CODE + r")"
        r"(?:\s+for\s+(?P<listing>.+?)(?:,\s*(?P<dates>" + DATES + r"))?)?\s*$")),
    ("confirmed", re.compile(
        r"^Reservation confirmed\s*[-–:]\s*(?P<guest>.+?)\s+arrives\b")),
    ("changed", re.compile(r"^Reservation (?:altered|updated|changed)\b")),
    ("message", re.compile(
        r"^(?:RE|Re):\s*Reservation at\s+(?P<listing>.+?)\s+for\s+(?P<dates>"
        + DATES + r")\s*$")),
    ("payout", re.compile(r"^(?:Payout sent|We sent your payout|Your payout)\b")),
]

# Body label -> event field (first capture group is the value).
FIELD_LABELS: list[tuple[str, re.Pattern[str]]] = [
    (field, re.compile(r"^\s*" + pat, re.M | re.I))
    for field, pat in [
        ("code", r"Confirmation code:\s*(" + CODE + r")"),
        ("guest_name", r"Guest:\s*(.+)"),
        ("listing_name", r"Listing:\s*(.+)"),
        ("check_in", r"Check-?in:\s*(.+)"),
        ("check_out", r"Check-?out:\s*(.+)"),
        ("party", r"Number of guests:\s*(\d+)"),
        ("guest_paid", r"(?:Total \(guest paid\)|Guest paid|Total):\s*(.+)"),
        ("payout", r"(?:Host payout|Payout|You earn):\s*(.+)"),
    ]
]

_MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
_RANGE = re.compile(
    r"(?P<m1>[A-Za-z]{3,9})\.? (?P<d1>\d{1,2})(?:, (?P<y1>\d{4}))?\s*[-–]\s*"
    r"(?:(?P<m2>[A-Za-z]{3,9})\.? )?(?P<d2>\d{1,2})(?:, (?P<y2>\d{4}))?")
_SINGLE = re.compile(r"(?P<m>[A-Za-z]{3,9})\.? (?P<d>\d{1,2})(?:, (?P<y>\d{4}))?")
_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP"}


def _month(name: str) -> int | None:
    return _MONTHS.get(name[:3].lower())


def parse_date(text: str, default_year: int) -> str | None:
    """'Jan 10, 2027' or '2027-01-10' -> ISO date; None if not a date."""
    text = text.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    m = _SINGLE.search(text)
    if not m or not _month(m["m"]):
        return None
    try:
        return datetime(int(m["y"] or default_year), _month(m["m"]),
                        int(m["d"])).strftime("%Y-%m-%d")
    except ValueError:
        return None


def parse_range(text: str, default_year: int) -> tuple[str | None, str | None]:
    """'Jan 10 - 14, 2027' / 'Jan 30 - Feb 2' -> (check_in, check_out) ISO."""
    m = _RANGE.search(text)
    if not m or not _month(m["m1"]) or (m["m2"] and not _month(m["m2"])):
        return None, None
    y1 = int(m["y1"] or m["y2"] or default_year)
    y2 = int(m["y2"] or m["y1"] or default_year)
    m1, m2 = _month(m["m1"]), _month(m["m2"] or m["m1"])
    if m["m2"] and (m2, int(m["d2"])) < (m1, int(m["d1"])):
        # Cross-year range with exactly one explicit year: the other side
        # is the year before (start) or after (end).
        if m["y2"] and not m["y1"]:
            y1 -= 1
        elif m["y1"] and not m["y2"]:
            y2 += 1
    try:
        a = datetime(y1, m1, int(m["d1"]))
        b = datetime(y2, m2, int(m["d2"]))
    except ValueError:
        return None, None
    if b < a and not (m["y1"] or m["y2"]):
        b = b.replace(year=b.year + 1)
    return a.strftime("%Y-%m-%d"), b.strftime("%Y-%m-%d")


def parse_money(text: str) -> tuple[int | None, str | None]:
    """'KES 52,000.00' / '$440.00' -> (whole units, currency code)."""
    m = re.search(r"([A-Z]{3})?\s*([$€£])?\s*([\d,]+(?:\.\d+)?)", text)
    if not m:
        return None, None
    try:
        amount = int(round(float(m[3].replace(",", ""))))
    except ValueError:
        return None, None
    return amount, m[1] or _SYMBOLS.get(m[2] or "")


def is_airbnb_address(addr: str) -> bool:
    """True for airbnb.com and its subdomains."""
    domain = addr.rsplit("@", 1)[-1].strip().lower()
    return "@" in addr and (domain == AIRBNB_DOMAIN
                            or domain.endswith("." + AIRBNB_DOMAIN))


_AUTH_COMMENT = re.compile(r"\([^)]*\)")
_AUTH_DOMAIN = re.compile(r"""\bheader\.[id]\s*=\s*["']?([^\s";']+)""", re.I)


DEFAULT_AUTHSERV = ("mx.google.com",)


def trusted_authservs() -> set[str]:
    """Authserv-ids whose Authentication-Results we believe: env
    PZ2_MAIL_AUTHSERV (comma-separated) or the Gmail default."""
    raw = os.environ.get("PZ2_MAIL_AUTHSERV", "")
    ids = {x.strip().lower() for x in raw.split(",") if x.strip()}
    return ids or set(DEFAULT_AUTHSERV)


def authenticated(raw: bytes) -> bool:
    """True when the TOPMOST Authentication-Results header was added by a
    trusted receiver (its authserv-id, the first segment, is in
    trusted_authservs()) and shows dkim=pass for airbnb.com or a subdomain
    (header.i or header.d). Never raises.

    Gmail is the supported receiver: it prepends its own result, so the
    topmost header is the only one a sender cannot forge. Header position
    alone proves nothing, hence the authserv-id check.
    """
    try:
        msg = email.message_from_bytes(raw)
        values = msg.get_all("Authentication-Results") or []
        if not values:
            return False
        value = _AUTH_COMMENT.sub(" ", " ".join(str(values[0]).split()))
        parts = value.split(";")
        authserv = parts[0].split()[0].lower() if parts[0].split() else ""
        if authserv not in trusted_authservs():
            return False
        for seg in parts[1:]:
            if not re.match(r"\s*dkim\s*=\s*pass\b", seg, re.I):
                continue
            for dom in _AUTH_DOMAIN.findall(seg):
                d = dom.rsplit("@", 1)[-1].strip(".").lower()
                if d == AIRBNB_DOMAIN or d.endswith("." + AIRBNB_DOMAIN):
                    return True
        return False
    except Exception:
        return False


def _hdr(msg, name: str) -> str:
    try:
        return " ".join(str(msg.get(name) or "").split())
    except Exception:
        return ""


def _body(msg, raw: bytes) -> str:
    try:
        part = msg.get_body(preferencelist=("plain", "html"))
        if part is not None:
            text = part.get_content()
            if part.get_content_type() == "text/html":
                text = re.sub(r"<[^>]+>", "\n", text)
            return str(text)
    except Exception:
        pass
    try:
        payload = msg.get_payload(decode=True)
        if isinstance(payload, bytes):
            return payload.decode("utf-8", "replace")
    except Exception:
        pass
    return raw.decode("utf-8", "replace")


def _occurred_at(date_header: str) -> str:
    try:
        dt = email.utils.parsedate_to_datetime(date_header)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return EPOCH


def _fallback(raw: bytes) -> ReservationEvent:
    """Last-resort event for mail that defeated the parser."""
    return ReservationEvent(
        kind="unrecognised", source_msg_id=hashlib.sha256(raw).hexdigest(),
        text=raw.decode("utf-8", "replace")[:5000], raw=raw)


def parse_email(raw: bytes) -> ReservationEvent | None:
    """Parse one email; None when the sender is not Airbnb. Never raises."""
    try:
        return _parse(raw)
    except Exception:
        return _fallback(raw)


def _parse(raw: bytes) -> ReservationEvent | None:
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    from_hdr = _hdr(msg, "From")
    display, addr = email.utils.parseaddr(from_hdr)
    if not is_airbnb_address(addr):
        return None
    subject, date_hdr = _hdr(msg, "Subject"), _hdr(msg, "Date")
    body = _body(msg, raw).strip()
    occurred_at = _occurred_at(date_hdr)
    year = int(occurred_at[:4])
    msg_id = _hdr(msg, "Message-ID") or hashlib.sha256(
        f"{date_hdr}\n{addr}\n{subject}\n{body}".encode("utf-8", "replace")).hexdigest()

    kind, groups = "unrecognised", {}
    for rule_kind, rx in SUBJECT_RULES:
        m = rx.search(subject)
        if m:
            kind, groups = rule_kind, {k: v for k, v in m.groupdict().items() if v}
            break
    ev = ReservationEvent(kind=kind, occurred_at=occurred_at, source_msg_id=msg_id,
                          text=f"{subject} | {body}", raw=raw)
    if kind == "unrecognised":
        return ev

    found = {f: m[1].strip() for f, rx in FIELD_LABELS if (m := rx.search(body))}
    code = found.get("code") or groups.get("code")
    if not code:
        hit = CODE_RE.search(subject) or CODE_RE.search(body)
        code = hit.group(0) if hit else None
    ev.confirmation_code = code
    ev.guest_name = found.get("guest_name") or groups.get("guest")
    if not ev.guest_name and kind == "message" and display:
        ev.guest_name = re.sub(r"\s+via Airbnb$", "", display.strip(), flags=re.I) or None
    ev.listing_name = found.get("listing_name") or groups.get("listing")
    if "check_in" in found:
        ev.check_in = parse_date(found["check_in"], year)
    if "check_out" in found:
        ev.check_out = parse_date(found["check_out"], year)
    if (ev.check_in is None or ev.check_out is None) and groups.get("dates"):
        a, b = parse_range(groups["dates"], year)
        ev.check_in, ev.check_out = ev.check_in or a, ev.check_out or b
    if "party" in found:
        ev.party = int(found["party"])
    for field in ("guest_paid", "payout"):
        if field in found:
            amount, cur = parse_money(found[field])
            setattr(ev, field, amount)
            ev.currency = ev.currency or cur
    return ev
