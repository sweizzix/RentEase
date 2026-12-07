"""Exercise housing decisions and database occupancy using independent connections."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from core import ApiError
from housing import SCHEMA, handle


class HousingDatabase:
    def __init__(self, path):
        self.path = path
        with self.db() as db:
            db.executescript("""
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT,
                    role TEXT, verified INTEGER, suspended INTEGER, password_hash TEXT
                );
                CREATE TABLE notifications (
                    user_id INTEGER, subject TEXT, message TEXT, created_at TEXT
                );
                CREATE TABLE audit_entries (
                    actor_id INTEGER, action TEXT, target TEXT, detail TEXT, created_at TEXT
                );
            """ + SCHEMA)
            db.executemany(
                "INSERT INTO users (id, name, role, verified, suspended) VALUES (?, ?, ?, ?, 0)",
                (
                    (1, "Host", "landlord", 1), (2, "First tenant", "student", 1),
                    (3, "Second tenant", "student", 1), (4, "Housing office", "office", 1),
                    (5, "Other host", "landlord", 0),
                ),
            )

    @contextmanager
    def db(self):
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection
        finally:
            connection.close()

    def file(self, mime, contents):
        return mime, contents


class HousingTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.app = HousingDatabase(Path(directory.name) / "housing.sqlite")
        with self.app.db() as db:
            self.users = {row["id"]: dict(row) for row in db.execute("SELECT * FROM users")}
        prop = self.call("POST", "/api/properties", 1, {
            "address": "24 Academic Way", "area": "University District", "latitude": 31.9, "longitude": 35.9,
        })["property"]
        self.listing_data = {
            "property_id": prop["id"], "title": "Campus studio", "rent": 300, "capacity": 1,
            "room_type": "Studio", "facilities": ["Wi-Fi", "Laundry", "wi-fi"],
            "available_from": "2030-01-01", "bills_included": True,
            "photo": "data:image/png;base64,iVBORw0KGgo=",
        }
        self.listing = self.call("POST", "/api/listings", 1, self.listing_data)["listing"]

    def call(self, method, path, user_id=None, data=None, query=None):
        return handle(self.app, method, path, query or {}, data or {}, self.users.get(user_id))

    def approve(self):
        return self.call("POST", f"/api/listings/{self.listing['id']}/moderate", 4, {"approved": True})

    def apply(self, student, start="2030-01-01", end="2030-01-20"):
        return self.call("POST", "/api/applications", student, {
            "listing_id": self.listing["id"], "message": "I would like to rent this room.",
            "start_date": start, "end_date": end,
        })["application"]

    def decide(self, application, decision="accepted", landlord=1):
        return self.call("POST", f"/api/applications/{application['id']}/decision", landlord, {
            "decision": decision,
        })["application"]

    def tenancy(self, db, start, end, student=2):
        return db.execute(
            "INSERT INTO tenancies(student_id, room_id, start_date, end_date, created_at) VALUES (?, ?, ?, ?, ?)",
            (student, self.listing["room_id"], start, end, start),
        ).lastrowid

    def test_moderation_search_and_photo_visibility(self):
        photo_path = self.listing["photo_url"]
        self.assertEqual(self.call("GET", "/api/listings"), {"listings": []})
        self.assertEqual(self.call("GET", photo_path, 1)[0], "image/png")
        with self.assertRaises(ApiError) as private:
            self.call("GET", photo_path, 2)
        self.assertEqual(private.exception.status, 404)
        self.approve()
        query = {
            "area": "university", "max_rent": "300", "room_type": "studio",
            "facility": "wi-fi,Laundry", "available": "2030-01-04",
        }
        result = self.call("GET", "/api/listings", query=query)["listings"]
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["facilities"], ["Wi-Fi", "Laundry"])
        self.assertEqual(self.call("GET", photo_path)[0], "image/png")
        with self.app.db() as db:
            self.tenancy(db, "2030-01-01", "2030-01-09")
        self.assertEqual(self.call("GET", "/api/listings", query=query), {"listings": []})
        query["available"] = "2030-01-09"
        self.assertEqual(len(self.call("GET", "/api/listings", query=query)["listings"]), 1)
        with self.app.db() as db:
            db.execute("UPDATE users SET suspended = 1 WHERE id = 1")
        self.assertEqual(self.call("GET", "/api/listings"), {"listings": []})
        with self.assertRaises(ApiError) as hidden:
            self.call("GET", photo_path)
        self.assertEqual(hidden.exception.status, 404)

    def test_unverified_landlord_cannot_submit_listing(self):
        prop = self.call("POST", "/api/properties", 5, {"address": "50 Main Road", "area": "Centre"})["property"]
        data = dict(self.listing_data, property_id=prop["id"])
        with self.assertRaises(ApiError) as rejected:
            self.call("POST", "/api/listings", 5, data)
        self.assertEqual(rejected.exception.status, 403)

    def test_decline_and_tenant_scope(self):
        self.approve()
        application = self.apply(2)
        with self.assertRaises(ApiError) as foreign:
            self.decide(application, landlord=5)
        self.assertEqual(foreign.exception.status, 404)
        self.assertEqual(self.decide(application, "declined")["status"], "declined")
        self.assertEqual(self.call("GET", "/api/applications", 3), {"applications": []})
        self.assertEqual(self.call("GET", "/api/tenancies", 2), {"tenancies": []})
        with self.assertRaises(ApiError) as invalid_transition:
            self.decide(application)
        self.assertEqual(invalid_transition.exception.status, 409)

    def test_concurrent_acceptances_create_one_tenancy_and_notification(self):
        self.approve()
        applications = [self.apply(2), self.apply(3)]
        ready = Barrier(2)

        def decide(application):
            ready.wait(timeout=5)
            try:
                return self.decide(application)
            except ApiError as problem:
                return problem.status

        with ThreadPoolExecutor(max_workers=2) as executor:
            decisions = list(executor.map(decide, applications))
        self.assertEqual(decisions.count(409), 1)
        winner = next(result for result in decisions if isinstance(result, dict))
        self.assertEqual(winner["status"], "accepted")
        self.assertEqual(self.decide(winner)["tenancy_id"], winner["tenancy_id"])
        with self.app.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tenancies").fetchone()[0], 1)
            self.assertEqual(db.execute(
                "SELECT COUNT(*) FROM notifications WHERE subject = 'Application accepted'"
            ).fetchone()[0], 1)
            self.assertEqual(db.execute(
                "SELECT COUNT(*) FROM applications WHERE status = 'pending'"
            ).fetchone()[0], 1)

    def test_capacity_counts_peak_occupancy_and_uses_half_open_dates(self):
        with self.app.db() as db:
            db.execute("UPDATE rooms SET capacity = 2 WHERE id = ?", (self.listing["room_id"],))
            first_id = self.tenancy(db, "2030-01-01", "2030-01-10")
            self.tenancy(db, "2030-01-10", "2030-01-20")
            self.tenancy(db, "2030-01-05", "2030-01-15", student=3)
            with self.assertRaisesRegex(sqlite3.IntegrityError, "room capacity exceeded"):
                self.tenancy(db, "2030-01-09", "2030-01-11", student=3)
            with self.assertRaisesRegex(sqlite3.IntegrityError, "room capacity exceeded"):
                db.execute("UPDATE tenancies SET end_date = '2030-01-12' WHERE id = ?", (first_id,))
            with self.assertRaisesRegex(sqlite3.IntegrityError, "room capacity exceeded"):
                db.execute("UPDATE rooms SET capacity = 1 WHERE id = ?", (self.listing["room_id"],))
            self.assertEqual(db.execute(
                "SELECT end_date FROM tenancies WHERE id = ?", (first_id,)
            ).fetchone()[0], "2030-01-10")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tenancies").fetchone()[0], 3)

    def test_database_rejects_concurrent_overbooking_without_api(self):
        ready = Barrier(2)

        def book(student):
            try:
                with self.app.db() as db:
                    ready.wait(timeout=5)
                    return self.tenancy(db, "2030-01-01", "2030-01-20", student)
            except sqlite3.IntegrityError as problem:
                return str(problem)

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(book, (2, 3)))
        self.assertEqual(results.count("room capacity exceeded"), 1)
        self.assertEqual(sum(isinstance(result, int) for result in results), 1)


if __name__ == "__main__":
    unittest.main()
