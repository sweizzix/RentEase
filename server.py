"""Run the RentEase application with Python 3.12 or newer."""
import argparse
import json
import logging
import mimetypes
import os
import re
import secrets
import smtplib
import sqlite3
import ssl
import threading
from contextlib import contextmanager
from email.message import EmailMessage
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from maintenance import clone

import housing
import identity
import repairs
from core import ApiError, audit, check_password, file_data, notify, password_hash, require, token_hash, utcnow


STATIC = Path(__file__).resolve().parent / "static"
DEMO_PASSWORD = "RentEaseDemo2026!"
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
 role TEXT NOT NULL CHECK(role IN ('student','landlord','office','admin')),
 password_hash TEXT, verified INTEGER NOT NULL DEFAULT 0,
 suspended INTEGER NOT NULL DEFAULT 0, suspension_reason TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
 token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS oidc_flows (
 state_hash TEXT PRIMARY KEY, binding_hash TEXT NOT NULL, nonce TEXT NOT NULL,
 verifier TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS oidc_codes (
 code_hash TEXT PRIMARY KEY, account TEXT NOT NULL, nonce TEXT NOT NULL,
 challenge TEXT NOT NULL, redirect_uri TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS notifications (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), subject TEXT NOT NULL,
 message TEXT NOT NULL, created_at TEXT NOT NULL, sent_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_entries (
 id INTEGER PRIMARY KEY, actor_id INTEGER REFERENCES users(id), action TEXT NOT NULL,
 target TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS verifications (
 id INTEGER PRIMARY KEY, landlord_id INTEGER NOT NULL REFERENCES users(id),
 identity_mime TEXT NOT NULL, identity_blob BLOB NOT NULL,
 ownership_mime TEXT NOT NULL, ownership_blob BLOB NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
 reason TEXT, created_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS verification_one_pending
 ON verifications(landlord_id) WHERE status='pending';
CREATE TABLE IF NOT EXISTS demo_seed (id INTEGER PRIMARY KEY CHECK(id=1));
"""


def row_dict(row):
    return dict(row) if row else None


def trimmed(data, field, minimum, maximum):
    value = data.get(field)
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise ApiError(400, f"Enter a valid {field.replace('_', ' ')}.")
    return value.strip()


class Application:
    def __init__(self, database_path, origin, *, demo=False, clock=utcnow):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.origin = origin.rstrip("/")
        self.demo = demo
        self.now = clock
        self.secure = self.origin.startswith("https://")
        self.signing_key = secrets.token_bytes(32)
        with self.db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA + housing.SCHEMA + repairs.SCHEMA)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.database_path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def timestamp(self):
        return int(self.now().timestamp())

    def create_session(self, db, user_id):
        token = secrets.token_urlsafe(32)
        db.execute("DELETE FROM sessions WHERE expires<=?", (self.timestamp(),))
        db.execute("INSERT INTO sessions VALUES(?,?,?)",
                   (token_hash(token), user_id, self.timestamp() + 43200))
        return token

    def session_user(self, token):
        if not token:
            return None
        with self.db() as db:
            user = db.execute("""SELECT u.id,u.name,u.email,u.role,u.verified,u.suspended
                                 FROM sessions s JOIN users u ON u.id=s.user_id
                                 WHERE s.token_hash=? AND s.expires>?""",
                              (token_hash(token), self.timestamp())).fetchone()
        return row_dict(user)

    def file(self, mime, content):
        return mime, content

    def auth(self, method, path, data, user, session):
        if method == "GET" and path == "/api/me":
            return {"user": user, "demo": self.demo}, None
        if method == "POST" and path == "/api/register":
            name = trimmed(data, "name", 2, 100)
            email = trimmed(data, "email", 5, 254).lower()
            password = data.get("password")
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or email.endswith("@student.example.test"):
                raise ApiError(400, "Enter a valid landlord email address.")
            if not isinstance(password, str) or not 12 <= len(password) <= 256:
                raise ApiError(400, "Use a password with 12–256 characters.")
            encoded = password_hash(password)
            with self.db() as db:
                try:
                    result = db.execute("INSERT INTO users(name,email,role,password_hash) VALUES(?,?,'landlord',?)",
                                        (name, email, encoded))
                except sqlite3.IntegrityError as error:
                    raise ApiError(409, "This email address is already registered.") from error
                self.revoke_session(db, session)
                token = self.create_session(db, result.lastrowid)
            return {"user": self.session_user(token)}, token
        if method == "POST" and path == "/api/login":
            email = trimmed(data, "email", 5, 254).lower()
            with self.db() as db:
                account = db.execute("SELECT id,password_hash FROM users WHERE email=? AND role<>'student'",
                                     (email,)).fetchone()
                if not account or not check_password(data.get("password"), account["password_hash"]):
                    raise ApiError(401, "Check your email address and password.")
                self.revoke_session(db, session)
                token = self.create_session(db, account["id"])
            return {"user": self.session_user(token)}, token
        if method == "POST" and path == "/api/logout":
            with self.db() as db:
                self.revoke_session(db, session)
            return {"ok": True}, ""
        return None

    def revoke_session(self, db, token):
        if token:
            db.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash(token),))

    def office(self, method, path, query, data, user):
        if path == "/api/verification" and method == "GET":
            landlord = require(user, "landlord")
            with self.db() as db:
                row = db.execute("""SELECT id,status,reason,created_at FROM verifications
                    WHERE landlord_id=? ORDER BY id DESC LIMIT 1""", (landlord["id"],)).fetchone()
            return {"verification": row_dict(row)}
        if path == "/api/verification" and method == "POST":
            landlord = require(user, "landlord")
            if landlord["verified"] or landlord["suspended"]:
                raise ApiError(409, "This account cannot request verification.")
            identity_mime, identity_blob = file_data(data.get("identity"), images_only=False)
            ownership_mime, ownership_blob = file_data(data.get("ownership"), images_only=False)
            with self.db() as db:
                db.execute("BEGIN IMMEDIATE")
                current = db.execute("SELECT verified,suspended FROM users WHERE id=?", (landlord["id"],)).fetchone()
                if current["verified"] or current["suspended"]:
                    raise ApiError(409, "This account cannot request verification.")
                if db.execute("SELECT id FROM verifications WHERE landlord_id=? AND status='pending'",
                              (landlord["id"],)).fetchone():
                    raise ApiError(409, "This account already has a pending request.")
                cursor = db.execute("""INSERT INTO verifications
                    (landlord_id,identity_mime,identity_blob,ownership_mime,ownership_blob,created_at)
                    VALUES(?,?,?,?,?,?)""", (landlord["id"], identity_mime, identity_blob,
                                               ownership_mime, ownership_blob, self.now().isoformat()))
                audit(db, landlord["id"], "verification_submitted", cursor.lastrowid)
            return {"id": cursor.lastrowid}
        if path == "/api/verifications" and method == "GET":
            require(user, "office")
            with self.db() as db:
                rows = db.execute("""SELECT v.id,v.landlord_id,v.status,v.reason,v.created_at,
                    u.name AS landlord_name,u.email FROM verifications v JOIN users u ON u.id=v.landlord_id
                    ORDER BY v.id DESC""").fetchall()
            return {"verifications": [dict(row) for row in rows]}
        match = re.fullmatch(r"/api/verifications/(\d+)/(decision|file/(identity|ownership))", path)
        if match and method in ({"POST"} if match[2] == "decision" else {"GET"}):
            office = require(user, "office")
            key = int(match[1])
            if match[3]:
                with self.db() as db:
                    columns = {"identity": "identity_mime,identity_blob",
                               "ownership": "ownership_mime,ownership_blob"}
                    row = db.execute(f"SELECT {columns[match[3]]} FROM verifications WHERE id=?", (key,)).fetchone()
                if not row:
                    raise ApiError(404, "Verification record not found.")
                return self.file(row[0], row[1])
            if type(data.get("approved")) is not bool:
                raise ApiError(400, "Choose approve or reject.")
            approved = data["approved"]
            reason = trimmed(data, "reason", 2, 300) if not approved else ""
            status = "approved" if approved else "rejected"
            with self.db() as db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute("""SELECT v.status,v.landlord_id,u.suspended FROM verifications v
                    JOIN users u ON u.id=v.landlord_id WHERE v.id=?""", (key,)).fetchone()
                if not row:
                    raise ApiError(404, "Verification record not found.")
                if row["status"] != "pending" or row["suspended"]:
                    raise ApiError(409, "This verification can no longer be decided.")
                db.execute("UPDATE verifications SET status=?,reason=? WHERE id=?", (status, reason, key))
                if approved:
                    db.execute("UPDATE users SET verified=1 WHERE id=?", (row["landlord_id"],))
                audit(db, office["id"], "verification_" + status, key, reason)
                notify(db, row["landlord_id"], "Verification " + status,
                       reason or "Your documents have been approved by the housing office.")
            return {"status": status}
        if path == "/api/landlords" and method == "GET":
            require(user, "office")
            with self.db() as db:
                rows = db.execute("""SELECT id,name,email,role,verified,suspended,suspension_reason
                                     FROM users WHERE role='landlord' ORDER BY name,id""").fetchall()
            return {"landlords": [dict(row) for row in rows]}
        match = re.fullmatch(r"/api/landlords/(\d+)/suspend", path)
        if match and method == "POST":
            office = require(user, "office")
            landlord_id = int(match[1])
            reason = trimmed(data, "reason", 2, 300)
            with self.db() as db:
                row = db.execute("""UPDATE users SET suspended=1,suspension_reason=?
                                    WHERE id=? AND role='landlord' AND suspended=0""", (reason, landlord_id))
                if not row.rowcount:
                    raise ApiError(409, "This landlord cannot be suspended.")
                audit(db, office["id"], "landlord_suspended", landlord_id, reason)
                notify(db, landlord_id, "Account suspended", reason)
            return {"ok": True}
        if path == "/api/dashboard" and method == "GET":
            require(user, "office")
            return self.dashboard(query)
        if path == "/api/audit" and method == "GET":
            require(user, "admin")
            with self.db() as db:
                rows = db.execute("""SELECT a.id,a.action,a.target,a.detail,a.created_at,
                    COALESCE(u.name,'System') AS actor_name FROM audit_entries a
                    LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 300""").fetchall()
            return {"audit": [dict(row) for row in rows]}
        if path == "/api/notifications" and method == "GET":
            account = require(user)
            with self.db() as db:
                rows = db.execute("""SELECT id,subject,message,created_at FROM notifications
                    WHERE user_id=? ORDER BY id DESC LIMIT 100""", (account["id"],)).fetchall()
            return {"notifications": [dict(row) for row in rows]}
        return None

    def dashboard(self, query):
        month = query.get("month", "")
        if month and (not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month) or month[:4] == "0000"):
            raise ApiError(400, "Choose a valid month.")
        landlord = query.get("landlord_id", "")
        if landlord and (not landlord.isascii() or not landlord.isdigit() or len(landlord) > 12):
            raise ApiError(400, "Choose a valid landlord.")
        day = self.now().date().isoformat()
        as_of = self.now().isoformat(timespec="microseconds")
        selected = int(landlord) if landlord else None
        active_listings = """FROM listings l JOIN rooms r ON l.room_id=r.id
            JOIN properties p ON r.property_id=p.id JOIN users u ON p.landlord_id=u.id
            WHERE l.status='approved' AND u.verified=1 AND u.suspended=0
            AND (? IS NULL OR u.id=?)"""
        with self.db() as db:
            vacant = db.execute("SELECT COUNT(DISTINCT r.id) " + active_listings + """
                AND l.available_from<=? AND (SELECT COUNT(*) FROM tenancies t
                    WHERE t.room_id=r.id AND t.start_date<=? AND t.end_date>?)<r.capacity""",
                                (selected, selected, day, day, day)).fetchone()[0]
            rents = db.execute("SELECT p.area, ROUND(AVG(l.rent),2) AS average_rent " + active_listings +
                               " GROUP BY p.area ORDER BY p.area", (selected, selected)).fetchall()
            cases = db.execute("""SELECT u.id AS landlord_id,u.name AS landlord_name,
                    SUM(CASE WHEN re.state IN ('scheduled','in_repair') OR
                       (re.state IN ('reported','landlord_review') AND julianday(re.deadline_at)>julianday(?))
                       THEN 1 ELSE 0 END) AS open,
                    SUM(CASE WHEN re.state='escalated' OR
                       (re.state IN ('reported','landlord_review') AND julianday(re.deadline_at)<=julianday(?))
                       THEN 1 ELSE 0 END) AS overdue,
                    SUM(CASE WHEN re.state IN ('resolved','rejected','withdrawn') THEN 1 ELSE 0 END) AS closed
                FROM repairs re JOIN tenancies t ON t.id=re.tenancy_id
                JOIN rooms r ON r.id=t.room_id JOIN properties p ON p.id=r.property_id
                JOIN users u ON u.id=p.landlord_id
                WHERE (?='' OR substr(re.created_at,1,7)=?) AND (? IS NULL OR u.id=?)
                GROUP BY u.id,u.name ORDER BY u.name""",
                               (as_of, as_of, month, month, selected, selected)).fetchall()
        return {"vacant_rooms": vacant, "average_rent_by_area": [dict(row) for row in rents],
                "by_landlord": [dict(row) for row in cases],
                "repairs": {key: sum(row[key] for row in cases) for key in ("open", "overdue", "closed")}}


class Handler(BaseHTTPRequestHandler):
    server_version = "RentEase"

    def do_GET(self):
        self.dispatch("GET")

    def do_POST(self):
        self.dispatch("POST")

    def cookie(self, name):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get("Cookie", ""))
        except CookieError:
            return ""
        return cookies[name].value if name in cookies else ""

    def set_cookie(self, name, value, max_age):
        secure = "; Secure" if self.server.app.secure else ""
        self.send_header("Set-Cookie", f"{name}={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}{secure}")

    def reply(self, status, content_type, body, *, session=None, oidc=None, location=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; frame-src https://www.openstreetmap.org; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        if self.server.app.secure:
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        if content_type == "application/pdf":
            self.send_header("Content-Disposition", 'attachment; filename="verification.pdf"')
        if session is not None:
            self.set_cookie("rentease_session", session, 43200 if session else 0)
        if oidc is not None:
            self.set_cookie("rentease_oidc", oidc, 300 if oidc else 0)
        if location:
            self.send_header("Location", location)
        self.end_headers()
        if body:
            self.wfile.write(body)

    def json_reply(self, status, payload, **options):
        self.reply(status, "application/json; charset=utf-8",
                   json.dumps(payload, ensure_ascii=False, allow_nan=False).encode(), **options)

    def body(self, form=False):
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ApiError(400, "Invalid request size.") from error
        if not 0 <= size <= 6_000_000:
            raise ApiError(413, "The upload exceeds the request limit.")
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0]
        if size and content_type != ("application/x-www-form-urlencoded" if form else "application/json"):
            raise ApiError(415, "Unsupported request type.")
        raw = self.rfile.read(size)
        try:
            data = dict(parse_qsl(raw.decode(), max_num_fields=30)) if form else json.loads(raw or b"{}")
        except (ValueError, UnicodeError) as error:
            raise ApiError(400, "Invalid request data.") from error
        if not isinstance(data, dict):
            raise ApiError(400, "Send a JSON object.")
        return data

    def dispatch(self, method):
        app = self.server.app
        if not self.server.verbose:
            self.log_request = lambda *args: None
        try:
            url = urlsplit(self.path)
            path = url.path
            query = dict(parse_qsl(url.query, keep_blank_values=True, max_num_fields=40))
            if self.headers.get("Host") not in {urlsplit(app.origin).netloc, "localhost:" + str(self.server.server_port),
                                                "127.0.0.1:" + str(self.server.server_port)}:
                raise ApiError(400, "Use the configured RentEase address.")
            if method == "POST" and self.headers.get("Origin") not in {None, app.origin}:
                raise ApiError(403, "Cross-site requests are blocked.")
            data = self.body(path == "/test-idp/token") if method == "POST" else {}
            token = self.cookie("rentease_session")
            if method == "GET" and path == "/oidc/start":
                location, binding = identity.start(app, query.get("account", "student1"))
                return self.reply(302, "text/plain", b"", oidc=binding, location=location)
            if method == "GET" and path == "/test-idp/authorize":
                return self.reply(302, "text/plain", b"", location=identity.authorize(app, query))
            if method == "GET" and path == "/oidc/callback":
                new_token = identity.callback(app, query, self.cookie("rentease_oidc"))
                with app.db() as db:
                    app.revoke_session(db, token)
                return self.reply(302, "text/plain", b"", session=new_token, oidc="", location="/")
            if method == "POST" and path == "/test-idp/token":
                with app.db() as db:
                    db.execute("BEGIN IMMEDIATE")
                    result = identity.exchange(app, db, data)
                return self.json_reply(200, result)
            if path.startswith("/api/"):
                user = app.session_user(token)
                authentication = app.auth(method, path, data, user, token)
                if authentication is not None:
                    payload, session = authentication
                    return self.json_reply(200, payload, session=session)
                result = app.office(method, path, query, data, user)
                if result is None:
                    result = housing.handle(app, method, path, query, data, user)
                if result is None:
                    result = repairs.handle(app, method, path, query, data, user)
                if isinstance(result, tuple):
                    return self.reply(200, *result)
                if result is not None:
                    return self.json_reply(200, result)
            if method == "GET" and path == "/health":
                with app.db() as db:
                    db.execute("SELECT 1").fetchone()
                return self.json_reply(200, {"status": "ok"})
            if method == "GET" and (path in ("/", "/style.css", "/app.js") or path.startswith("/assets/")):
                asset = (STATIC / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
                if asset.is_relative_to(STATIC) and asset.is_file():
                    media = mimetypes.guess_type(str(asset))[0] or "application/octet-stream"
                    return self.reply(200, media, asset.read_bytes())
            raise ApiError(404, "This page or action could not be found.")
        except ApiError as error:
            self.json_reply(error.status, {"error": str(error)})
        except (BrokenPipeError, ConnectionResetError):
            return
        except (ValueError, OverflowError):
            self.json_reply(400, {"error": "Invalid request value."})
        except Exception:
            logging.exception("Request failed")
            self.json_reply(500, {"error": "The request could not be completed."})


class Server(ThreadingHTTPServer):
    request_queue_size = 256
    daemon_threads = True

    def __init__(self, address, app, *, verbose=False):
        self.app = app
        self.verbose = verbose
        super().__init__(address, Handler)


def seed_demo(app):
    with app.db() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT id FROM demo_seed").fetchone():
            return
        demo_hash = password_hash(DEMO_PASSWORD)
        accounts = [("Nour Haddad", "landlord@example.test", "landlord", 1),
                    ("Housing Office", "office@example.test", "office", 0),
                    ("Audit Administrator", "admin@example.test", "admin", 0)]
        for name, email, role, verified in accounts:
            db.execute("INSERT INTO users(name,email,role,verified,password_hash) VALUES(?,?,?,?,?)",
                       (name, email, role, verified, demo_hash))
        owner = db.execute("SELECT id FROM users WHERE email='landlord@example.test'").fetchone()[0]
        now = app.now().isoformat()
        listings = [
            ("The Olive Room", "16 University Street", "University Street", 165, 1, "Single",
             ["Wi-Fi", "Desk", "Laundry"], 32.4939, 35.9902, True),
            ("Courtyard Studio", "8 Al Husn Road", "Al Husn", 235, 1, "Studio",
             ["Wi-Fi", "Kitchen", "Private bath"], 32.4887, 35.8897, False),
            ("The East House", "12 East Market Road", "Al Hay Al Sharqi", 115, 2, "Shared",
             ["Wi-Fi", "Balcony", "Laundry"], 32.5534, 35.8663, True),
            ("Juniper Study Room", "33 University Street", "University Street", 180, 1, "Single",
             ["Desk", "Wi-Fi", "Private bath"], 32.4954, 35.9868, True),
            ("Northlight Studio", "24 Al Husn Road", "Al Husn", 205, 2, "Studio",
             ["Kitchen", "Desk", "Wi-Fi"], 32.4831, 35.8946, True),
            ("The Terrace Room", "42 East Market Road", "Al Hay Al Sharqi", 135, 2, "Shared",
             ["Balcony", "Laundry", "Wi-Fi"], 32.5552, 35.8751, False),
        ]
        for title, address, area, rent, capacity, kind, facilities, lat, lon, bills in listings:
            property_id = db.execute("""INSERT INTO properties(landlord_id,address,area,latitude,longitude,created_at)
                                    VALUES(?,?,?,?,?,?)""", (owner, address, area, lat, lon, now)).lastrowid
            room_id = db.execute("INSERT INTO rooms(property_id,capacity,room_type,facilities) VALUES(?,?,?,?)",
                                 (property_id, capacity, kind, json.dumps(facilities))).lastrowid
            asset = STATIC / "assets" / f"room-{kind.lower()}.webp"
            db.execute("""INSERT INTO listings(room_id,title,rent,available_from,bills_included,
                status,created_at,photo_mime,photo_data) VALUES(?,?,?,?,?,'approved',?,?,?)""",
                       (room_id, title, rent, "2026-01-01", int(bills), now,
                        "image/webp" if asset.is_file() else None, asset.read_bytes() if asset.is_file() else None))
        db.execute("INSERT INTO demo_seed VALUES(1)")


def deliver_email(app):
    smtp_host = os.getenv("RENTEASE_SMTP_HOST")
    if not smtp_host:
        return
    sender = os.environ["RENTEASE_SMTP_FROM"]
    with app.db() as db:
        pending = db.execute("""SELECT n.id,n.subject,n.message,u.email FROM notifications n
            JOIN users u ON u.id=n.user_id WHERE n.sent_at IS NULL ORDER BY n.id LIMIT 100""").fetchall()
    if not pending:
        return
    with smtplib.SMTP(smtp_host, int(os.getenv("RENTEASE_SMTP_PORT", "587")), timeout=10) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        user = os.getenv("RENTEASE_SMTP_USER")
        if user:
            smtp.login(user, os.environ["RENTEASE_SMTP_PASSWORD"])
        for row in pending:
            letter = EmailMessage()
            letter["From"], letter["To"], letter["Subject"] = sender, row["email"], row["subject"]
            letter.set_content(row["message"])
            smtp.send_message(letter)
            with app.db() as db:
                db.execute("UPDATE notifications SET sent_at=? WHERE id=?", (app.now().isoformat(), row["id"]))


def background(app, stop, interval):
    until_sweep = 0
    backup_directory = os.getenv("RENTEASE_BACKUP_DIR")
    last_backup = None
    while not stop.is_set():
        if app.timestamp() >= until_sweep:
            try:
                repairs.escalate(app)
            except Exception:
                logging.exception("Repair sweep failed")
            until_sweep = app.timestamp() + interval
        try:
            deliver_email(app)
        except Exception:
            logging.exception("Email delivery failed; captured notifications remain available")
        day = app.now().date().isoformat()
        if backup_directory and day != last_backup:
            try:
                destination = Path(backup_directory) / f"rentease-{day}.db"
                clone(app.database_path, destination, replace=True)
                last_backup = day
            except Exception:
                logging.exception("Daily database backup failed")
        stop.wait(min(30, interval))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default=os.getenv("RENTEASE_BIND", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("RENTEASE_PORT", "8000")))
    parser.add_argument("--database", default=os.getenv("RENTEASE_DATABASE", "data/rentease.db"))
    parser.add_argument("--origin", default=os.getenv("RENTEASE_ORIGIN"))
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    origin = args.origin or f"http://127.0.0.1:{args.port}"
    parsed = urlsplit(origin)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.path not in {"", "/"} or parsed.query or parsed.fragment or parsed.username:
        parser.error("Use an HTTP(S) origin containing only the scheme, hostname and optional port.")
    if not args.demo and parsed.scheme != "https":
        parser.error("Non-demo instances require an HTTPS origin and TLS reverse proxy.")
    interval = int(os.getenv("RENTEASE_ESCALATION_SECONDS", "3600"))
    if interval < 1:
        parser.error("The repair sweep interval must be positive.")
    app = Application(args.database, origin, demo=args.demo)
    if args.demo:
        seed_demo(app)
    else:
        with app.db() as db:
            if db.execute("SELECT id FROM demo_seed").fetchone():
                parser.error("A demo database cannot be reused for a non-demo instance.")
    server = Server((args.bind, args.port), app, verbose=args.verbose)
    stop = threading.Event()
    worker = threading.Thread(target=background, args=(app, stop, interval), daemon=True)
    worker.start()
    print(f"RentEase is running at {app.origin}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()


if __name__ == "__main__":
    main()
