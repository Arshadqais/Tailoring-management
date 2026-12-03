import argparse
import base64
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import sys
import time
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
SHOP_USERNAME = "jalal"
SESSION_AGE = 12 * 60 * 60
SESSION_COOKIE = "jalal_session"
SESSIONS = {}
LOGIN_LOCK = Lock()
FAILED_LOGINS = []
PASSWORD_HASH = b""
PASSWORD_SALT = b""
SECURE_COOKIE = False
TWILIO = tuple(os.environ.get(key, "") for key in (
    "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"
))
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
            CREATE TABLE IF NOT EXISTS shop_login (
                id INTEGER PRIMARY KEY CHECK (id = 1), salt BLOB NOT NULL, digest BLOB NOT NULL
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


def configure_password():
    global PASSWORD_SALT, PASSWORD_HASH
    password = os.environ.get("TAILOR_PASSWORD")
    with closing(connect()) as conn, conn:
        saved = conn.execute("SELECT salt, digest FROM shop_login WHERE id = 1").fetchone()
        if password is None and saved:
            PASSWORD_SALT, PASSWORD_HASH = saved
            return
        if password is None:
            if not sys.stdin.isatty():
                raise SystemExit("Set TAILOR_PASSWORD or start Jalal Tailors in an interactive terminal.")
            password = getpass.getpass("Choose a Jalal Tailors password (8 characters minimum): ")
            if password != getpass.getpass("Confirm password: "):
                raise SystemExit("Passwords did not match. Start the app again to retry.")
        if not 8 <= len(password) <= 256 or not password.strip():
            raise SystemExit("Choose a password between 8 and 256 characters.")
        PASSWORD_SALT = secrets.token_bytes(16)
        PASSWORD_HASH = hash_password(password, PASSWORD_SALT)
        conn.execute("INSERT OR REPLACE INTO shop_login VALUES (1, ?, ?)", (PASSWORD_SALT, PASSWORD_HASH))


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

    def authorized(self):
        with LOGIN_LOCK:
            return SESSIONS.get(self.session_token(), 0) > time.monotonic()

    def session_cookie(self, token, age):
        secure = "; Secure" if SECURE_COOKIE else ""
        return f"{SESSION_COOKIE}={token}; Path=/; Max-Age={age}; HttpOnly; SameSite=Strict{secure}"

    def login(self, data):
        username = data.get("username")
        password = data.get("password")
        if not isinstance(username, str) or len(username) > 64 or not isinstance(password, str) or len(password) > 256:
            self.api(400, {"error": "invalid"})
            return
        with LOGIN_LOCK:
            now = time.monotonic()
            FAILED_LOGINS[:] = [attempt for attempt in FAILED_LOGINS if now - attempt < 30]
            if len(FAILED_LOGINS) >= 5:
                status, result, cookie = 429, {"error": "try_later"}, None
            elif username.strip().casefold() != SHOP_USERNAME or not hmac.compare_digest(
                hash_password(password, PASSWORD_SALT), PASSWORD_HASH
            ):
                FAILED_LOGINS.append(now)
                status, result, cookie = 401, {"error": "invalid_credentials"}, None
            else:
                FAILED_LOGINS.clear()
                for token, expires in list(SESSIONS.items()):
                    if expires <= now:
                        SESSIONS.pop(token)
                SESSIONS.pop(self.session_token(), None)
                token = secrets.token_urlsafe(32)
                SESSIONS[token] = now + SESSION_AGE
                status, result, cookie = 200, {"ok": True}, self.session_cookie(token, SESSION_AGE)
        self.api(status, result, cookie)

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
            if not self.authorized():
                self.api(401, {"error": "login_required"})
                return
            self.get_api(path)
            return
        if path in ASSETS:
            file, mime = ASSETS[path]
            asset = ROOT / "web" / file
            if asset.is_file():
                self.reply(200, asset.read_bytes(), mime + ("; charset=utf-8" if mime.startswith("text/") else ""))
                return
        self.send_error(HTTPStatus.NOT_FOUND)

    def get_api(self, path):
        if path == "/api/state":
            with closing(connect()) as conn:
                customers = [dict(row) for row in conn.execute("SELECT * FROM customers ORDER BY id DESC")]
                for customer in customers:
                    customer["measurements"] = json.loads(customer["measurements"])
                orders = [dict(row) for row in conn.execute("""
                    SELECT id, customer_id, created_at, due, status, sms, recipient, message
                    FROM orders ORDER BY id DESC
                """)]
            self.api(200, {"customers": customers, "orders": orders, "autoSms": all(TWILIO)})
            return
        match = re.fullmatch(r"/api/orders/([0-9]{1,18})/receipt", path)
        if match:
            with closing(connect()) as conn:
                row = conn.execute("SELECT receipt FROM orders WHERE id=?", (int(match[1]),)).fetchone()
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
            if path == "/api/login":
                self.login(data)
                return
            if path == "/api/logout":
                with LOGIN_LOCK:
                    SESSIONS.pop(self.session_token(), None)
                self.api(200, {"ok": True}, self.session_cookie("", 0))
                return
            if not self.authorized():
                self.api(401, {"error": "login_required"})
                return
            status, result = self.mutate(path, data)
            self.api(status, result)
        except (ValueError, TypeError, OverflowError):
            self.api(400, {"error": "invalid"})
        except sqlite3.Error:
            self.api(503, {"error": "database"})

    def mutate(self, path, data):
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
                    saved = conn.execute("SELECT measurements FROM customers WHERE id=?", (customer_id,)).fetchone()
                    if saved is None:
                        return 404, {"error": "missing"}
                    previous = json.loads(saved["measurements"])
                measurements = {key: value for key, value in (previous | measurements).items() if value}
                encoded = json.dumps(measurements, ensure_ascii=False)
                values = name, phone, encoded, notes
                if customer_id is None:
                    customer_id = conn.execute(
                        "INSERT INTO customers (name, phone, measurements, notes) VALUES (?, ?, ?, ?)", values
                    ).lastrowid
                else:
                    conn.execute(
                        "UPDATE customers SET name=?, phone=?, measurements=?, notes=? WHERE id=?",
                        (*values, customer_id),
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
        match = re.fullmatch(r"/api/orders/([0-9]+)/ready", path)
        if match:
            return self.ready(int(match[1]))
        return 404, {"error": "missing"}

    def ready(self, order_id):
        with closing(connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            order = conn.execute("""
                SELECT orders.*, customers.phone, customers.name FROM orders
                JOIN customers ON customers.id = orders.customer_id WHERE orders.id=?
            """, (order_id,)).fetchone()
            if not order:
                return 404, {"error": "missing"}
            if order["status"] == "ready":
                return 200, {"sms": order["sms"], "phone": order["recipient"], "message": order["message"]}
            phone = order["phone"]
            message = f"Assalam o Alaikum {order['name']}, aap ke kapray tayyar hain. Aap dukaan se le sakte hain."
            sms = "sending" if all(TWILIO) else "manual"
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
    args = parser.parse_args()
    if args.backup is not None:
        backup_database(args.backup)
        raise SystemExit(0)
    host = os.environ.get("TAILOR_HOST", "127.0.0.1")
    SECURE_COOKIE = host not in {"127.0.0.1", "localhost"}
    initialize()
    configure_password()
    with ThreadingHTTPServer((host, int(os.environ.get("PORT", "3000"))), Handler) as server:
        print(f"Jalal Tailors listening on {server.server_address}", flush=True)
        server.serve_forever()
