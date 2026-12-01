import base64
import hmac
import json
import os
import re
import sqlite3
from contextlib import closing
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get("TAILOR_DB", ROOT / "data" / "tailor.sqlite3"))
PIN = os.environ.get("TAILOR_PASSWORD", "")
TWILIO = tuple(os.environ.get(key, "") for key in (
    "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_FROM"
))
FIELDS = {
    "kameezLambai", "tera", "bazoo", "kamar", "kera", "chathi",
    "shalwarLambai", "pancha", "chorhai", "collarPattaType",
    "collarPattaSize", "kafType", "kafSize", "pattiKaj", "pattiSize",
    "pocketType", "pocketSize", "frontPocket", "frontPocketSize",
}
ASSETS = {
    "/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"), "/sw.js": ("sw.js", "text/javascript"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/icon.png": ("icon.png", "image/png"), "/icon-512.png": ("icon-512.png", "image/png"),
    "/atelier.webp": ("atelier.webp", "image/webp"),
}


def connect():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize():
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(connect()) as conn, conn:
        conn.executescript("""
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
    measurements = {k: str(v).strip()[:60] for k, v in fields.items() if k in FIELDS and str(v).strip()}
    return name, phone, json.dumps(measurements, ensure_ascii=False), str(data.get("notes", "")).strip()[:500]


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
    def authorized(self):
        if not PIN:
            return True
        expected = "Basic " + base64.b64encode(f"tailor:{PIN}".encode()).decode()
        if hmac.compare_digest(self.headers.get("Authorization", "").encode(), expected.encode()):
            return True
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="Darzi Desk"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        return False

    def reply(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def api(self, status, data):
        self.reply(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def do_GET(self):
        if not self.authorized():
            return
        path = urlsplit(self.path).path
        if path == "/api/state":
            with closing(connect()) as conn:
                customers = [dict(row) for row in conn.execute("SELECT * FROM customers ORDER BY id DESC")]
                for customer in customers:
                    customer["measurements"] = json.loads(customer["measurements"])
                orders = [dict(row) for row in conn.execute("SELECT * FROM orders ORDER BY id DESC")]
            self.api(200, {"customers": customers, "orders": orders, "autoSms": all(TWILIO)})
            return
        if path in ASSETS:
            file, mime = ASSETS[path]
            asset = ROOT / "web" / file
            if asset.is_file():
                self.reply(200, asset.read_bytes(), mime + ("; charset=utf-8" if mime.startswith("text/") else ""))
                return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if not self.authorized():
            return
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
            status, result = self.mutate(urlsplit(self.path).path, data)
            self.api(status, result)
        except (ValueError, TypeError, OverflowError):
            self.api(400, {"error": "invalid"})
        except sqlite3.Error:
            self.api(503, {"error": "database"})

    def mutate(self, path, data):
        if path == "/api/customers":
            values = customer_data(data)
            customer_id = data.get("id")
            new_order = data.get("newOrder") is True
            due = date.fromisoformat(data["due"]).isoformat() if new_order and data.get("due") else None
            with closing(connect()) as conn, conn:
                if customer_id is None:
                    customer_id = conn.execute(
                        "INSERT INTO customers (name, phone, measurements, notes) VALUES (?, ?, ?, ?)", values
                    ).lastrowid
                elif type(customer_id) is not int:
                    raise ValueError("id")
                elif not conn.execute(
                    "UPDATE customers SET name=?, phone=?, measurements=?, notes=? WHERE id=?",
                    (*values, customer_id)
                ).rowcount:
                    return 404, {"error": "missing"}
                if new_order:
                    conn.execute(
                        "INSERT INTO orders (customer_id, created_at, due) VALUES (?, ?, ?)",
                        (customer_id, date.today().isoformat(), due),
                    )
            return 200, {"id": customer_id}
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
    host = os.environ.get("TAILOR_HOST", "127.0.0.1")
    if host not in {"127.0.0.1", "::1", "localhost"} and not PIN:
        raise SystemExit("Set TAILOR_PASSWORD before binding to a public interface.")
    initialize()
    with ThreadingHTTPServer((host, int(os.environ.get("PORT", "3000"))), Handler) as server:
        print(f"Darzi Desk listening on {server.server_address}", flush=True)
        server.serve_forever()
