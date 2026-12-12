"""Plain English -> SQL for the Free SQL screen (Directors only).

Uses the Claude Code command-line tool (`claude`) that is installed and
logged in on this machine with John's Claude account — no API key. It runs
one non-interactive request with ALL tools switched off, in an empty
temporary folder, so it can only answer in text.

Sends Claude the database STRUCTURE (CREATE TABLE statements, minus
users.password_hash), the small notification-type lookup list and today's
date, plus the user's question. No business data rows are sent. The SQL
that comes back is only put into the editor: it runs only when the user
presses Run, through the same read-only guards as hand-typed SQL.

Setup (once): install Claude Code and log in by running `claude` in
Terminal. If it lives somewhere unusual, set PZ2_CLAUDE_CLI to its path.
"""

import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from datetime import date

CLI_TIMEOUT = 120   # seconds

MODEL = "claude-opus-5-5"

HIDDEN = {"users": {"password_hash"}}


class NotReady(Exception):
    """The feature isn't set up on this machine (CLI missing)."""


class TranslateError(Exception):
    """Claude couldn't produce SQL; the message is shown to the user."""


def find_cli():
    """Full path of the claude CLI, or None. The web server may not have the
    same PATH as Terminal, so also look in the usual install places."""
    candidates = [os.environ.get("PZ2_CLAUDE_CLI", ""), shutil.which("claude")]
    home = os.path.expanduser("~")
    candidates += [os.path.join(home, ".local", "bin", "claude"),
                   os.path.join(home, ".claude", "local", "claude"),
                   "/opt/homebrew/bin/claude", "/usr/local/bin/claude"]
    for c in candidates:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def status():
    """None if ready, else a sentence saying what is missing."""
    if find_cli() is None:
        return ("Claude Code isn't installed on this computer yet. Install it "
                "and log in once by running `claude` in Terminal, then try "
                "again (no restart needed).")
    return None


def schema_text(conn):
    """CREATE TABLE statements with hidden columns removed, plus the
    notification-type lookup table (labels only, no personal data)."""
    parts = []
    for name, sql in conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name"):
        for col in HIDDEN.get(name, ()):
            sql = re.sub(rf"\n\s*{col}\b[^\n]*", "", sql)
        parts.append(sql + ";")
    try:
        rows = conn.execute("SELECT id, notification_type FROM t_notifications "
                            "ORDER BY id").fetchall()
        parts.append("-- t_notifications rows (id: notification_type):\n" +
                     "\n".join(f"--   {r[0]}: {r[1]}" for r in rows))
    except sqlite3.Error:
        pass
    return "\n\n".join(parts)


SYSTEM = """You turn plain-English questions about a guest house's database into one SQLite query.

The business: Pumzika-Tu, a 4-suite guest house in Kwale County, Kenya. The \
database holds guests, Airbnb bookings, Airbnb email messages, invoices and \
the price list.

Rules for the SQL you write:
- Exactly ONE read-only statement: SELECT, or WITH ... SELECT. Never write \
INSERT, UPDATE, DELETE, DROP, ALTER, PRAGMA or ATTACH — they will be refused.
- Use only tables and columns that appear in the schema below. If the question \
can't be answered from them, say so instead of guessing.
- users.password_hash does not exist for you — never select it, and never use \
SELECT * on the users table.
- SQLite dialect. Dates are text 'YYYY-MM-DD'; use date('now') for today.
- This SQLite rejects outer-column references inside a subquery's ORDER BY; \
use window functions (ROW_NUMBER() OVER ...) instead.
- A booking is cancelled when an Airbnb message of notification_type \
'Cancellation' contains its confirmation code: EXISTS (SELECT 1 FROM message \
cm JOIN t_notifications cn ON cn.id = cm.t_notification_id WHERE \
cn.notification_type = 'Cancellation' AND cm.orig_txt LIKE '%' || \
b.confirmation_code || '%'). Leave cancelled bookings out unless asked.
- If asked to change data (delete, update, add), say plainly that this \
screen can only look at data, and write a SELECT that shows the rows \
concerned. Don't point to other screens or tools — you don't know what the \
app has.
- Give columns short, readable aliases. Add ORDER BY so results read sensibly. \
Add LIMIT 200 unless the question asks for everything or for a count.

Reply in exactly this format and nothing else:
EXPLANATION: <one or two plain sentences, for a non-technical owner, on what the query shows>
SQL:
<the query>

If the question can't be answered from this database, reply:
EXPLANATION: <why, in plain words>
SQL:
NONE

Database schema:
"""


def parse_reply(text):
    """(explanation, sql or None) from Claude's reply."""
    m = re.search(r"EXPLANATION:\s*(.*?)\s*SQL:\s*(.*)\Z", text, re.S)
    if not m:
        raise TranslateError("Claude's answer wasn't in the expected shape. "
                             "Try rephrasing the question.")
    explanation = m.group(1).strip()
    sql = m.group(2).strip()
    sql = re.sub(r"^```(?:sql)?\s*|\s*```$", "", sql, flags=re.I).strip()
    if not sql or sql.upper().rstrip(";") == "NONE":
        return explanation, None
    return explanation, sql


def _cli_env():
    """The CLI must use the logged-in Claude account, never an API key that
    happens to be in the environment."""
    env = dict(os.environ)
    for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL"):
        env.pop(k, None)
    return env


def translate(question, conn, cli=None):
    """Plain English -> (explanation, sql or None). Raises NotReady or
    TranslateError with a message fit to show on screen."""
    question = (question or "").strip()
    if not question:
        raise TranslateError("Type a question first.")
    if len(question) > 2000:
        raise TranslateError("Please keep the question under 2,000 characters.")
    cli = cli or find_cli()
    if cli is None:
        raise NotReady(status())

    cmd = [cli, "-p",                      # one request, then exit
           "--output-format", "json",
           "--model", MODEL,
           "--tools", "",                  # no built-in tools: text only
           "--strict-mcp-config",          # no connectors (Gmail, Drive, ...)
           "--setting-sources", "",        # ignore personal settings/hooks
           "--no-session-persistence",     # don't save the chat to disk
           "--system-prompt", SYSTEM + schema_text(conn)]
    prompt = f"Today is {date.today().isoformat()}.\n\nQuestion: {question}"
    workdir = tempfile.mkdtemp(prefix="pz2_nl2sql_")
    try:
        proc = subprocess.run(cmd, input=prompt, capture_output=True,
                              text=True, timeout=CLI_TIMEOUT, cwd=workdir,
                              env=_cli_env())
    except subprocess.TimeoutExpired:
        raise TranslateError(f"Claude took longer than {CLI_TIMEOUT} seconds. "
                             "Try again, or a simpler question.")
    except OSError as exc:
        raise NotReady(f"Couldn't start Claude Code ({exc}).")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    try:
        out = json.loads(proc.stdout)
    except ValueError:
        out = None
    if not isinstance(out, dict):
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise TranslateError("Claude Code didn't answer as expected"
                             + (f": {detail[-1][:200]}" if detail else ".")
                             + " Check it works by running `claude` in Terminal.")
    text = str(out.get("result") or "")
    if out.get("is_error") or proc.returncode != 0:
        low = text.lower()
        if "login" in low or "log in" in low or "auth" in low:
            raise NotReady("Claude Code isn't logged in. Run `claude` in "
                           "Terminal once and log in with your Claude account.")
        if "limit" in low:
            raise TranslateError("Your Claude usage limit has been reached for "
                                 "now — try again later. " + text[:200])
        if "connect" in low or "network" in low or "offline" in low:
            raise TranslateError("Couldn't reach Claude — is the internet "
                                 "connection up? You can still type SQL by hand.")
        raise TranslateError("Claude Code reported a problem: "
                             + (text[:300] or "no details"))
    return parse_reply(text)
