import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from collections import deque
from contextlib import closing
from datetime import date, datetime
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("TAILOR_DB", ROOT / "data" / "tailor.sqlite3"))
SESSION_AGE = 12 * 60 * 60
SESSION_COOKIE = "jalal_session"
SESSIONS = {}
LOGIN_LOCK = Lock()
AUTH_ATTEMPTS = deque()
SECURE_COOKIE = False
TWILIO = tuple(os.environ.get(key, "") for key in (
    "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"
))
SMS_ACCOUNTS = {item.strip() for item in os.environ.get("TAILOR_SMS_ACCOUNT_IDS", "").split(",")}
FIELDS = {
    "kameezLambai", "tera", "bazoo", "kamar", "kera", "chathi",
    "shalwarLambai", "pancha", "chorhai", "collarPattaType",
    "collarPattaSize", "kafType", "kafSize", "pattiKaj", "pattiSize",
    "pocketType", "pocketSize", "frontPocket", "frontPocketSize",
    "shirtWidth", "sidePockets", "hemShape", "buttonColor", "cuffStyle", "buttonType",
}
ASSETS = {
    "/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"), "/sw.js": ("sw.js", "text/javascript"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/icon.png": ("icon.png", "image/png"), "/icon-512.png": ("icon-512.png", "image/png"),
    "/atelier.webp": ("atelier.webp", "image/webp"),
    "/login-background.webp": ("login-background.webp", "image/webp"),
}


def connect():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA synchronous = FULL")
    return conn


def initialize():
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(connect()) as conn, conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE,
                salt BLOB NOT NULL, digest BLOB NOT NULL
            );
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL,
                measurements TEXT NOT NULL, notes TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id),
                created_at TEXT NOT NULL, due TEXT, status TEXT NOT NULL DEFAULT 'pending',
                sms TEXT NOT NULL DEFAULT 'none', recipient TEXT, message TEXT
            );
        """)
        conn.execute("BEGIN IMMEDIATE")
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(orders)")}
        if "receipt" not in columns:
            conn.execute("ALTER TABLE orders ADD COLUMN receipt TEXT")
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(customers)")}
        if "account_id" not in columns:
            conn.execute("ALTER TABLE customers ADD COLUMN account_id INTEGER REFERENCES accounts(id)")
        if "serial_no" not in columns:
            conn.execute("ALTER TABLE customers ADD COLUMN serial_no INTEGER")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS customer_serial ON customers(account_id, serial_no)")
        conn.execute("CREATE INDEX IF NOT EXISTS orders_customer ON orders(customer_id)")


def backup_database(destination):
    if not DB.is_file():
        raise SystemExit(f"No database found at {DB}. Start Jalal Tailors first.")
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with destination.open("xb"):
            pass
    except FileExistsError:
        raise SystemExit(f"Backup already exists: {destination}") from None

    try:
        with closing(connect()) as live, closing(sqlite3.connect(destination)) as backup:
            live.backup(backup)
            if backup.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("Backup integrity check failed.")
    except (OSError, sqlite3.Error):
        destination.unlink(missing_ok=True)
        raise
    print(f"Backup saved to {destination}")


def hash_password(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def auto_sms_enabled(account_id):
    return all(TWILIO) and str(account_id) in SMS_ACCOUNTS


def customer_data(data):
    name = str(data.get("name", "")).strip()
    phone = re.sub(r"[\s()\-]", "", str(data.get("phone", "")))
    if re.fullmatch(r"03[0-9]{9}", phone):
        phone = "+92" + phone[1:]
    if not name or len(name) > 100 or not re.fullmatch(r"\+[1-9][0-9]{7,14}", phone):
        raise ValueError("customer")
    fields = data.get("measurements", {})
    if not isinstance(fields, dict):
        raise ValueError("customer")
    measurements = {
        key: str(value).strip()[:60] if value is not None else ""
        for key, value in fields.items() if key in FIELDS
    }
    return name, phone, measurements, str(data.get("notes", "")).strip()[:500]


def order_amount(value):
    if value is None or value == "":
        return None
    if type(value) not in (int, str) or not re.fullmatch(r"[0-9]{1,9}", str(value)):
        raise ValueError("amount")
    return int(value)


def sms_request(phone, message):
    sid, token, sender = TWILIO
    auth = base64.b64encode(f"{sid}:{token}".encode()).decode()
    payload = {"To": phone, "Body": message}
    payload["MessagingServiceSid" if sender.startswith("MG") else "From"] = sender
    request = Request(
        f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
        data=urlencode(payload).encode(), headers={"Authorization": f"Basic {auth}"},
    )
    try:
        with urlopen(request, timeout=10) as response:
            return "queued" if response.status == 201 else "unknown"
    except HTTPError as exc:
        with exc:
            try:
                payload = json.loads(exc.read(4096))
                code = payload.get("code") if isinstance(payload, dict) else None
            except (ValueError, OSError):
                code = None
        print(f"Twilio SMS request returned HTTP {exc.code}, provider code {code if type(code) is int else 'unavailable'}", flush=True)
        return "failed" if 400 <= exc.code < 500 else "unknown"
    except OSError:
        return "unknown"


class Handler(BaseHTTPRequestHandler):
    def session_token(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return ""
        return cookie[SESSION_COOKIE].value if SESSION_COOKIE in cookie else ""

    def current_account(self):
        with LOGIN_LOCK:
            session = SESSIONS.get(self.session_token())
            return session[1] if session and session[0] > time.monotonic() else None

    def session_cookie(self, token, age):
        secure = "; Secure" if SECURE_COOKIE else ""
        return f"{SESSION_COOKIE}={token}; Path=/; Max-Age={age}; HttpOnly; SameSite=Strict{secure}"

    def authenticate(self, data, signup):
        username = data.get("username")
        password = data.get("password")
        if not isinstance(username, str) or not isinstance(password, str) or len(password) > 256:
            raise ValueError("credentials")
        username = username.strip().lower()
        if not re.fullmatch(r"[a-z0-9_.-]{3,32}", username):
            raise ValueError("username")
        if signup and (len(password) < 8 or not password.strip()):
            raise ValueError("password")

        with LOGIN_LOCK, closing(connect()) as conn, conn:
            now = time.monotonic()
            while AUTH_ATTEMPTS and now - AUTH_ATTEMPTS[0][0] >= 30:
                AUTH_ATTEMPTS.popleft()
            if len(AUTH_ATTEMPTS) >= 120 or sum(name == username for _, name in AUTH_ATTEMPTS) >= 8:
                return 429, {"error": "try_later"}, None
            AUTH_ATTEMPTS.append((now, username))
            if signup:
                salt = secrets.token_bytes(16)
                digest = hash_password(password, salt)
                account_id = conn.execute(
                    "INSERT INTO accounts(username, salt, digest) VALUES (?, ?, ?) ON CONFLICT(username) DO NOTHING",
                    (username, salt, digest),
                ).lastrowid
                if not account_id:
                    return 409, {"error": "username_taken"}, None
                conn.commit()
            else:
                account = conn.execute("SELECT * FROM accounts WHERE username=?", (username,)).fetchone()
                salt, digest = (account["salt"], account["digest"]) if account else (bytes(16), bytes(64))
                valid = hmac.compare_digest(hash_password(password, salt), digest)
                if not account or not valid:
                    return 401, {"error": "invalid_credentials"}, None
                account_id = account["id"]

            for token, (expires, _) in list(SESSIONS.items()):
                if expires <= now:
                    SESSIONS.pop(token)
            SESSIONS.pop(self.session_token(), None)
            token = secrets.token_urlsafe(32)
            SESSIONS[token] = (now + SESSION_AGE, account_id)
            return 201 if signup else 200, {"ok": True}, self.session_cookie(token, SESSION_AGE)

    def reply(self, status, body, content_type, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def api(self, status, data, cookie=None):
        self.reply(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8", cookie)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            account_id = self.current_account()
            if account_id is None:
                self.api(401, {"error": "login_required"})
                return
            self.get_api(path, account_id)
            return
        if path in ASSETS:
            file, mime = ASSETS[path]
            asset = ROOT / "web" / file
            if asset.is_file():
                self.reply(200, asset.read_bytes(), mime + ("; charset=utf-8" if mime.startswith("text/") else ""))
                return
        self.send_error(HTTPStatus.NOT_FOUND)

    def get_api(self, path, account_id):
        if path == "/api/state":
            with closing(connect()) as conn:
                customers = [dict(row) for row in conn.execute("""
                    SELECT id, serial_no, name, phone, measurements, notes
                    FROM customers WHERE account_id=? ORDER BY serial_no DESC
                """, (account_id,))]
                for customer in customers:
                    customer["measurements"] = json.loads(customer["measurements"])
                orders = [dict(row) for row in conn.execute("""
                    SELECT o.id, o.customer_id, o.created_at, o.due, o.status, o.sms, o.recipient, o.message
                    FROM orders o JOIN customers c ON c.id=o.customer_id
                    WHERE c.account_id=? ORDER BY o.id DESC
                """, (account_id,))]
            self.api(200, {"customers": customers, "orders": orders, "autoSms": auto_sms_enabled(account_id)})
            return
        match = re.fullmatch(r"/api/orders/([0-9]{1,18})/receipt", path)
        if match:
            with closing(connect()) as conn:
                row = conn.execute("""
                    SELECT o.receipt FROM orders o JOIN customers c ON c.id=o.customer_id
                    WHERE o.id=? AND c.account_id=?
                """, (int(match[1]), account_id)).fetchone()
            if row:
                self.api(200, {"receipt": json.loads(row["receipt"]) if row["receipt"] else None})
                return
        self.api(404, {"error": "missing"})

    def do_POST(self):
        if self.headers.get_content_type() != "application/json" or self.headers.get("Sec-Fetch-Site") == "cross-site":
            self.api(415, {"error": "request"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 32768:
                raise ValueError("request")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("request")
            path = urlsplit(self.path).path
            if path in {"/api/login", "/api/signup"}:
                self.api(*self.authenticate(data, signup=path == "/api/signup"))
                return
            if path == "/api/logout":
                with LOGIN_LOCK:
                    SESSIONS.pop(self.session_token(), None)
                self.api(200, {"ok": True}, self.session_cookie("", 0))
                return
            account_id = self.current_account()
            if account_id is None:
                self.api(401, {"error": "login_required"})
                return
            status, result = self.mutate(path, data, account_id)
            self.api(status, result)
        except (ValueError, TypeError, OverflowError):
            self.api(400, {"error": "invalid"})
        except sqlite3.Error:
            self.api(503, {"error": "database"})

    def mutate(self, path, data, account_id):
        if path == "/api/customers":
            name, phone, measurements, notes = customer_data(data)
            customer_id = data.get("id")
            new_order = data.get("newOrder") is True
            due = date.fromisoformat(data["due"]).isoformat() if new_order and data.get("due") else None
            price = order_amount(data.get("price")) if new_order else None
            quantity = order_amount(data.get("quantity", 1)) if new_order else None
            if new_order and not quantity:
                raise ValueError("quantity")
            order_id = None
            with closing(connect()) as conn, conn:
                conn.execute("BEGIN IMMEDIATE")
                previous = {}
                if customer_id is not None:
                    if type(customer_id) is not int:
                        raise ValueError("id")
                    saved = conn.execute(
                        "SELECT measurements FROM customers WHERE id=? AND account_id=?", (customer_id, account_id)
                    ).fetchone()
                    if saved is None:
                        return 404, {"error": "missing"}
                    previous = json.loads(saved["measurements"])
                measurements = {key: value for key, value in (previous | measurements).items() if value}
                encoded = json.dumps(measurements, ensure_ascii=False)
                values = name, phone, encoded, notes
                if customer_id is None:
                    customer_id = conn.execute("""
                        INSERT INTO customers (name, phone, measurements, notes, account_id, serial_no)
                        SELECT ?, ?, ?, ?, ?, COALESCE(MAX(serial_no), 0) + 1 FROM customers WHERE account_id=?
                    """, (*values, account_id, account_id)).lastrowid
                else:
                    conn.execute(
                        "UPDATE customers SET name=?, phone=?, measurements=?, notes=? WHERE id=? AND account_id=?",
                        (*values, customer_id, account_id),
                    )
                if new_order:
                    receipt = json.dumps({
                        "name": name, "phone": phone, "measurements": measurements, "notes": notes,
                        "price": price, "quantity": quantity,
                    }, ensure_ascii=False)
                    order_id = conn.execute(
                        "INSERT INTO orders (customer_id, created_at, due, receipt) VALUES (?, ?, ?, ?)",
                        (customer_id, date.today().isoformat(), due, receipt),
                    ).lastrowid
            return 200, {"id": customer_id, "orderId": order_id}
        match = re.fullmatch(r"/api/orders/([0-9]{1,18})/ready", path)
        if match:
            return self.ready(int(match[1]), account_id)
        return 404, {"error": "missing"}

    def ready(self, order_id, account_id):
        with closing(connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            order = conn.execute("""
                SELECT orders.*, customers.phone, customers.name FROM orders
                JOIN customers ON customers.id = orders.customer_id WHERE orders.id=? AND customers.account_id=?
            """, (order_id, account_id)).fetchone()
            if not order:
                return 404, {"error": "missing"}
            if order["status"] == "ready":
                return 200, {"sms": order["sms"], "phone": order["recipient"], "message": order["message"]}
            phone = order["phone"]
            message = f"Assalam o Alaikum {order['name']}, aap ke kapray tayyar hain. Aap dukaan se le sakte hain."
            sms = "sending" if auto_sms_enabled(account_id) else "manual"
            conn.execute(
                "UPDATE orders SET status='ready', sms=?, recipient=?, message=? WHERE id=?",
                (sms, phone, message, order_id),
            )
        if sms == "sending":
            sms = sms_request(phone, message)
            with closing(connect()) as conn, conn:
                conn.execute("UPDATE orders SET sms=? WHERE id=?", (sms, order_id))
        return 200, {"sms": sms, "phone": phone, "message": message}


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="Run the Jalal Tailors website or back up its database.")
    default_backup = DB.parent / "backups" / f"tailor-{datetime.now():%Y%m%d-%H%M%S}.sqlite3"
    parser.add_argument("--backup", nargs="?", const=default_backup, type=Path, metavar="FILE",
                        help="Make a consistent backup, optionally at a specified file path.")
    parser.add_argument("--list-accounts", action="store_true", help="List account IDs for SMS configuration.")
    args = parser.parse_args()
    if args.backup is not None:
        backup_database(args.backup)
        raise SystemExit(0)
    host = os.environ.get("TAILOR_HOST", "127.0.0.1")
    SECURE_COOKIE = host not in {"127.0.0.1", "localhost"}
    initialize()
    if args.list_accounts:
        with closing(connect()) as conn:
            for account in conn.execute("SELECT id, username FROM accounts ORDER BY id"):
                print(f"{account['id']}\t{account['username']}")
        raise SystemExit(0)
    with ThreadingHTTPServer((host, int(os.environ.get("PORT", "3000"))), Handler) as server:
        print(f"Jalal Tailors listening on {server.server_address}", flush=True)
        server.serve_forever()
