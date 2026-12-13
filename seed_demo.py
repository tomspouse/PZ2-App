"""Build a demo database full of made-up data, for running PZ2 locally.

    python3 seed_demo.py              # writes data/pz2_demo.sqlite3
    python3 seed_demo.py --force      # rebuild it from scratch

It only ever writes data/pz2_demo.sqlite3 and instance/demo_credentials.txt.
PZ2_DB is deliberately ignored, so a rebuild can never reach the app's
real database through an inherited environment.

Every guest, booking and message here is invented. Demo users get random
passwords, written to instance/demo_credentials.txt (readable only by you,
and never committed).
"""

import os
import secrets
import sqlite3
import sys

from werkzeug.security import generate_password_hash

import migrate

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.join(APP_DIR, "data", "pz2_demo.sqlite3")
CREDENTIALS = os.path.join(APP_DIR, "instance", "demo_credentials.txt")

SCHEMA_FILES = ["schema_for_tests.sql", "migration_phase2.sql",
                "migration_phase2b.sql"]
AFTER_ROLES = ["migration_phase3.sql", "migration_phase3b.sql",
               "migration_phase4_todo.sql"]

ROLES = ["Sysadmin", "Director", "Invoice Clerk", "Chef", "Manager"]
# (name, full name, roles). Duty Director comes from migration_phase3.
USERS = [
    ("John", "John (owner)", ["Director"]),
    ("Amina", "Amina Wanjiru", ["Director", "Duty Director"]),
    ("Ben", "Ben Otieno", ["Invoice Clerk"]),
    ("Juma", "Juma Mwangi", ["Chef"]),
    ("Admin", "Demo Sysadmin", ["Sysadmin"]),
    # Kitchen screen: only the Wallboard role (added by migration 0002).
    ("Kitchen", "Kitchen wallboard", ["Wallboard"]),
]

GUESTS = [
    ("Erika Mustermann", "erika.demo@example.com", "German", "German", "EUR"),
    ("James Whitfield", "james.demo@example.com", "British", "English", "GBP"),
    ("Priya Raman", "priya.demo@example.com", "Indian", "English", "INR"),
    ("Lars Andersen", None, "Danish", "Danish", "EUR"),
    ("Wanjiku Kamau", "wanjiku.demo@example.com", "Kenyan", "Swahili", "KES"),
    ("Sophie Martin", None, "French", "French", "EUR"),
    ("Michael Brooks", "michael.demo@example.com", "American", "English", "USD"),
    ("Fatima Al Mansoori", None, "Emirati", "Arabic", "AED"),
]

# (menuref, description, category, KES price, levy, unit)
PRICES = [
    ("KROOM1", "Room night, Ndovu suite (double)", "Accommodation", 13000, "Y", "NTE"),
    ("KROOM2", "Room night, Klipspringer suite", "Accommodation", 11000, "Y", "NTE"),
    ("KROOM3", "Room night, Tembo family suite", "Accommodation", 16000, "Y", "NTE"),
    ("KBRK01", "Breakfast", "Sale of food", 1200, "N", "PC"),
    ("KDIN01", "Three-course dinner", "Sale of food", 3500, "N", "PC"),
    ("KSOD01", "Soft drink", "Sale of drinks", 250, "N", "BO"),
    ("KBEER1", "Tusker lager", "Sale of drinks", 400, "N", "BO"),
    ("KWALK1", "Guided Shimba Hills walk", "Sale of Activities", 4500, "Y", "PC"),
    ("KTRAN1", "Airport transfer, Ukunda", "Transport", 6000, "N", "PC"),
    ("KDISC1", "Courtesy discount", "Courtesy Discount", 500, "N", "C62"),
]

# (guest index, check-in offset days, nights, suite, party, code, paid, payout)
BOOKINGS = [
    (0, 1, 4, "Ndovu", 2, "HMDEMO0001", 520, 442),
    (1, 3, 2, "Klipspringer", 1, "HMDEMO0002", 210, 178),
    (4, 5, 3, "Tembo", 4, "HMDEMO0003", 390, 331),
    (2, 12, 5, "Ndovu", 2, "HMDEMO0004", 640, 544),
    (3, 6, 2, "Klipspringer", 2, "HMDEMO0005", 230, 195),
    (5, -40, 3, "Ndovu", 2, "HMDEMO0006", 400, 340),
    (6, -15, 4, "Tembo", 3, "HMDEMO0007", 560, 476),
    (7, 8, 2, "Tembo", 2, "HMDEMO0099", 300, 255),   # cancelled (has a cancellation message)
]
CANCELLED_CODES = {"HMDEMO0099"}

# Rooms named after the suites; one single unit per room (with the listing
# name Airbnb shows) and one pair unit that lets two rooms together.
ROOMS = [("Ndovu", 2, 2), ("Klipspringer", 1, 2), ("Tembo", 3, 4)]
UNITS = [("Ndovu", "Pumzika-Tu - Ndovu suite", ["Ndovu"]),
         ("Klipspringer", "Pumzika-Tu - Klipspringer suite", ["Klipspringer"]),
         ("Tembo", "Pumzika-Tu - Tembo family suite", ["Tembo"]),
         ("Ndovu + Klipspringer", "Pumzika-Tu - Ndovu and Klipspringer",
          ["Ndovu", "Klipspringer"])]


def build(db_path: str) -> dict[str, str]:
    """Create the demo DB at db_path; return {user name: password}."""
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    for f in SCHEMA_FILES:
        conn.executescript(open(os.path.join(APP_DIR, f)).read())
    conn.executemany("INSERT INTO role (description) VALUES (?)",
                     [(r,) for r in ROLES])
    passwords = {}
    for name, full, _ in USERS:
        pw = secrets.token_urlsafe(9)
        passwords[name] = pw
        conn.execute("INSERT INTO users (name, fullname, password_hash) "
                     "VALUES (?, ?, ?)", (name, full, generate_password_hash(pw)))
    for f in AFTER_ROLES:
        conn.executescript(open(os.path.join(APP_DIR, f)).read())
    migrate.apply(conn)
    for name, beds, max_guests in ROOMS:
        conn.execute("INSERT INTO room (name, beds, max_guests) VALUES (?, ?, ?)",
                     (name, beds, max_guests))
    for name, listing, rooms in UNITS:
        cur = conn.execute("INSERT INTO unit (name, airbnb_listing_name) VALUES (?, ?)",
                           (name, listing))
        for r in rooms:
            conn.execute("INSERT INTO unit_room (unit_id, room_id) "
                         "SELECT ?, id FROM room WHERE name = ?", (cur.lastrowid, r))
    for name, _, roles in USERS:
        for role in roles:
            conn.execute(
                "INSERT INTO link_user_role (user_id, role_id) "
                "SELECT u.id, r.id FROM users u, role r "
                "WHERE u.name = ? AND r.description = ?", (name, role))

    for full, email, nat, lang, cur in GUESTS:
        conn.execute(
            "INSERT INTO guest (fullname, email, nationality, preferred_language, "
            "preferred_currency, notes) VALUES (?, ?, ?, ?, ?, 'Demo guest')",
            (full, email, nat, lang, cur))
    guest_ids = [r[0] for r in conn.execute("SELECT id FROM guest ORDER BY id")]

    for ref, desc, cat, kes, levy, uom in PRICES:
        conn.execute(
            "INSERT INTO price_list (menuref, name, description, category_id, "
            "currency, price, kes_price, tourism_levy_applicable, tax_type, "
            "unit_of_measure) SELECT ?, ?, ?, id, 'KES', ?, ?, ?, 'no_vat', ? "
            "FROM category WHERE name = ?",
            (ref, desc, desc, kes, kes, levy, uom, cat))

    usd = conn.execute("SELECT id FROM currency WHERE code='USD'").fetchone()[0]
    for gi, start, nights, suite, party, code, paid, payout in BOOKINGS:
        conn.execute(
            "INSERT INTO bookings (guest_id, booking_date, check_in, check_out, "
            "suite, num_coming, confirmation_code, guest_paid, host_payout, "
            "currency_id, status, unit_id) VALUES (?, date('now', '-30 days'), "
            "date('now', ?), date('now', ?), ?, ?, ?, ?, ?, ?, ?, "
            "(SELECT id FROM unit WHERE name = ?))",
            (guest_ids[gi], f"{start:+d} days", f"{start + nights:+d} days",
             suite, party, code, paid, payout, usd,
             "cancelled" if code in CANCELLED_CODES else "confirmed", suite))

    conn.executemany("INSERT INTO t_notifications (id, notification_type) VALUES (?, ?)",
                     [(1, "Guest message in a booking thread"),
                      (2, "Reservation confirmed"), (11, "Cancellation")])
    conn.execute("INSERT INTO msg_cat (name, description) VALUES "
                 "('Action required', 'Needs a reply from the host')")
    bid = {code: i for i, code in conn.execute("SELECT id, confirmation_code FROM bookings")}
    msgs = [
        (guest_ids[0], "IN", bid["HMDEMO0001"], 1,
         "RE: Reservation for Pumzika-tu | Hello! Could we arrange an airport "
         "transfer from Ukunda on arrival?"),
        (guest_ids[0], "OUT", bid["HMDEMO0001"], 1,
         "RE: Reservation for Pumzika-tu | Karibu! Yes, our driver will meet you."),
        (guest_ids[1], "IN", bid["HMDEMO0002"], 2,
         "Reservation confirmed - James Whitfield arrives in 3 days"),
        (guest_ids[4], "IN", bid["HMDEMO0003"], 1,
         "RE: Reservation for Pumzika-tu | Is the family suite suitable for a baby?"),
        (None, "IN", None, 11, "Canceled: Reservation HMDEMO0099 for 2 nights"),
    ]
    conn.executemany(
        "INSERT INTO message (guest_id, direction, booking_id, t_notification_id, "
        "orig_txt) VALUES (?, ?, ?, ?, ?)", msgs)

    john = conn.execute("SELECT id FROM users WHERE name='John'").fetchone()[0]
    conn.executemany(
        "INSERT INTO todo (title, priority, due_date, created_by) "
        "VALUES (?, ?, date('now', ?), ?)",
        [("Restock the Ndovu suite minibar", "Normal", "+2 days", john),
         ("Service the generator", "High", "-1 days", john)])
    conn.commit()
    conn.close()
    return passwords


def main(argv: list[str]) -> int:
    # Never inherit the application's database target (PZ2_DB) here.
    # The only accepted argument is --force; anything else is refused
    # before either output file is touched.
    extra = [a for a in argv[1:] if a != "--force"]
    if extra:
        print(f"Unknown argument(s): {' '.join(extra)}. Only --force is supported.")
        return 2
    db_path = DEFAULT_DB
    if os.path.exists(db_path):
        if "--force" not in argv:
            print(f"{db_path} already exists. Use --force to rebuild it.")
            return 1
        os.remove(db_path)
    passwords = build(db_path)
    os.makedirs(os.path.dirname(CREDENTIALS), exist_ok=True)  # instance/
    creds = CREDENTIALS
    fd = os.open(creds, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write("PZ2 demo logins (made-up data only)\n\n")
        for name, _, roles in USERS:
            f.write(f"{name:<8} {passwords[name]:<16} {', '.join(roles)}\n")
    print(f"Demo database: {db_path}")
    print(f"Demo logins:   {creds}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
