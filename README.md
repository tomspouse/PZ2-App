# PZ2 IMS - Tom's fork

The invoicing app for Pumzika-Tu (a 4-room guest house in Shimba Hills,
Kenya): guests, a multi-currency price list, invoices approved by the Duty
Director, and a read-only database browser. This fork runs on made-up demo
data only.

## Run it on your Mac

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 seed_demo.py
PZ2_DB=data/pz2_demo.sqlite3 python3 app.py
```

Then open http://127.0.0.1:5001. The demo logins (one per role) are in
`instance/demo_credentials.txt`. Rebuild the demo data any time with
`python3 seed_demo.py --force`.

## Settings (environment variables)

| Variable | Default | What it does |
|---|---|---|
| `PZ2_DB` | `data/pz2_ims.sqlite3` | Database file |
| `PZ2_SECRET_KEY` | key file in `instance/` | Signs login sessions - set it on any server |
| `PZ2_HOST` / `PZ2_PORT` | `127.0.0.1` / `5001` | Where the dev server listens |
| `PZ2_SECURE_COOKIES` | off | Set `1` when served over HTTPS |
| `PZ2_FX_LIVE` | on | Set `0` to skip live exchange rates (stored rates are used) |

On a server, run it with gunicorn: `gunicorn wsgi:app`.

## Mail intake

Airbnb bookings, cancellations and guest messages are read from a dedicated
Gmail mailbox (needs 2-Step Verification and a Gmail app password). The
mailbox is read-only to us: nothing is flagged, moved or deleted.

| Variable | Default | What it does |
|---|---|---|
| `PZ2_MAIL_USER` / `PZ2_MAIL_PASSWORD` | unset | Mailbox login (app password); unset means intake is off |
| `PZ2_MAIL_HOST` | `imap.gmail.com` | IMAP server |
| `PZ2_MAIL_FOLDER` | `INBOX` | Folder to read |
| `PZ2_MAIL_EVERY` | `300` | Seconds between watcher polls |

```bash
python3 -m ingest fetch                    # read the mailbox once
python3 -m ingest watch                    # poll forever (also a launch.json entry)
python3 -m ingest import <dir> [--dry-run] # a folder of .eml files
python3 -m ingest reprocess [--all]        # re-parse stored mail after a parser fix
python3 -m ingest calibrate <dir>          # counts and masked subject shapes only
```

Use `PZ2_DB` to pick the database; run `python3 manage.py migrate` first.
`fetch` exits 2 when mail settings are unset and 1 when the run recorded an
error. The tests use only synthetic mail in `tests/fixtures/airbnb/`.

Mail read from the mailbox is trusted only when the receiving server vouches
for it. Gmail is the supported receiver: the topmost `Authentication-Results`
header must name a trusted authserv-id (default `mx.google.com`; set
`PZ2_MAIL_AUTHSERV`, comma-separated, to change it) and show `dkim=pass` for
airbnb.com or a subdomain. Do not point intake at a server that does not
prepend its own result. Anything else is skipped and counted
as "skipped", never stored. A folder given to `import` is operator-supplied and
is not checked this way. Run `python3 manage.py migrate` after updating (0003 and 0004
date migrated cancellations and flag them as a durable baseline, so an old
confirmation cannot reinstate them).

## Users and passwords

Nobody can set their own first password from the login screen. The
Sysadmin sets it from Terminal:

```bash
PZ2_DB=data/pz2_demo.sqlite3 python3 manage.py set-password <name>
```

Signed-in users change their own password from the Password link.

## Tests

All four suites run offline, each in its own process:

```bash
pip install -r requirements-dev.txt
python3 -m pytest
```

One suite on its own: `PYTHONPATH=. python3 tests/test_security.py`.
