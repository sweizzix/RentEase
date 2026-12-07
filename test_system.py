"""Integration tests that exercise the real server, sessions, and SQLite."""
import base64
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

import repairs
from maintenance import clone
from server import Application, DEMO_PASSWORD, Server, seed_demo


PNG = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0"
       "lEQVR42mP8/x8AAwMCAO+aFYQAAAAASUVORK5CYII=")
PDF = "data:application/pdf;base64," + base64.b64encode(b"%PDF-1.4\nSynthetic test").decode()


class Client:
    def __init__(self, base):
        self.base = base
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))

    def request(self, path, data=None, headers=None):
        body = None if data is None else json.dumps(data).encode()
        headers = dict(headers or {})
        if data is not None:
            headers["Content-Type"] = "application/json"
        try:
            response = self.opener.open(Request(self.base + path, data=body, headers=headers), timeout=10)
        except HTTPError as error:
            response = error
        with response:
            payload = response.read()
            if response.headers.get_content_type() == "application/json":
                payload = json.loads(payload)
            return response.status, payload

    def login(self, role):
        return self.request("/api/login", {"email": f"{role}@example.test", "password": DEMO_PASSWORD})


class SystemTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.time = datetime(2026, 11, 18, 9, tzinfo=timezone.utc)
        self.app = Application(Path(self.temp.name) / "test.db", "http://127.0.0.1", demo=True,
                               clock=lambda: self.time)
        seed_demo(self.app)
        self.server = Server(("127.0.0.1", 0), self.app)
        self.app.origin += f":{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.client = Client(self.app.origin)

    def get(self, client, path):
        status, result = client.request(path)
        self.assertEqual(status, 200, result)
        return result

    def post(self, client, path, data):
        status, result = client.request(path, data)
        self.assertEqual(status, 200, result)
        return result

    def role(self, role):
        client = Client(self.app.origin)
        self.assertEqual(client.login(role)[0], 200)
        return client

    def student(self, code="student1"):
        client = Client(self.app.origin)
        self.get(client, "/oidc/start?account=" + code)
        self.assertEqual(self.get(client, "/api/me")["user"]["role"], "student")
        return client

    def apply(self, student, listing=1):
        return self.post(student, "/api/applications", {
            "listing_id": listing, "message": "Synthetic enrollment",
            "start_date": "2026-11-18", "end_date": "2027-01-01"})["application"]["id"]

    def accept(self, landlord, application):
        return self.post(landlord, f"/api/applications/{application}/decision",
                         {"decision": "accepted"})

    def report(self, student, tenancy, urgency):
        return self.post(student, "/api/repairs", {"tenancy_id": tenancy, "category": "Water",
            "urgency": urgency, "description": "Synthetic issue", "photo": PNG})["repair"]

    def test_snapshot_and_restore_include_committed_state_and_capacity_rules(self):
        student = self.student()
        landlord = self.role("landlord")
        self.accept(landlord, self.apply(student))
        backup = Path(self.temp.name) / "backup.db"
        restored = Path(self.temp.name) / "restore.db"
        clone(self.app.database_path, backup, replace=True)
        clone(backup, restored)
        with self.assertRaises(FileExistsError):
            clone(backup, restored)
        with self.assertRaises(ValueError):
            clone(restored, restored)
        app = Application(restored, self.app.origin, demo=True)
        with app.db() as database:
            self.assertEqual(database.execute("SELECT COUNT(*) FROM tenancies").fetchone()[0], 1)
            self.assertEqual(database.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(database.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE name='tenancy_capacity_insert'").fetchone()[0], 1)

    def test_identity_sessions_status_and_write_origin(self):
        self.assertIsNone(self.get(self.client, "/api/me")["user"])
        self.assertEqual(self.get(self.client, "/health"), {"status": "ok"})
        self.assertEqual(self.client.request("/api/dashboard")[0], 401)
        self.assertEqual(self.client.request("/oidc/callback?state=invalid&code=invalid")[0], 400)
        student = self.student()
        self.assertEqual(student.request("/api/dashboard")[0], 403)
        self.assertEqual(student.request("/api/logout", {}, {"Origin": "https://example.invalid"})[0], 403)
        self.post(student, "/api/logout", {})
        self.assertIsNone(self.get(student, "/api/me")["user"])
        self.assertEqual(self.client.request("/api/login",
            {"email": "office@example.test", "password": "wrong"})[0], 401)

    def test_verification_documents_moderation_and_suspension(self):
        landlord, office, admin = self.client, self.role("office"), self.role("admin")
        self.post(landlord, "/api/register", {"name": "Test Owner", "email": "new@example.test",
                                             "password": "Synthetic-Password-32"})
        prop = self.post(landlord, "/api/properties", {"address": "12 Test Rd", "area": "Test Area",
                            "latitude": 32.4, "longitude": 36.0})["property"]["id"]
        listing = {"property_id": prop, "title": "Synthetic room", "rent": 100, "capacity": 2,
                   "room_type": "Single", "facilities": ["Desk"], "available_from": "2026-11-18",
                   "bills_included": True, "photo": PNG}
        self.assertEqual(landlord.request("/api/listings", listing)[0], 403)
        self.assertEqual(landlord.request("/api/verification", {"identity": PNG, "ownership": "bad"})[0], 400)
        key = self.post(landlord, "/api/verification", {"identity": PNG, "ownership": PDF})["id"]
        document = f"/api/verifications/{key}/file/identity"
        for role, status in [(Client(self.app.origin), 401), (admin, 403),
                             (landlord, 403), (self.student(), 403), (office, 200)]:
            self.assertEqual(role.request(document)[0], status)
        self.post(office, f"/api/verifications/{key}/decision", {"approved": True})
        entry = self.post(landlord, "/api/listings", listing)["listing"]
        self.assertEqual(self.get(self.client, "/api/listings?area=Test+Area")["listings"], [])
        self.post(office, f"/api/listings/{entry['id']}/moderate", {"approved": True})
        results = self.get(self.client, "/api/listings?area=Test+Area&max_rent=100&facility=Desk")["listings"]
        self.assertEqual([item["id"] for item in results], [entry["id"]])
        self.assertEqual(self.client.request(results[0]["photo_url"])[0], 200)
        user_id = self.get(landlord, "/api/me")["user"]["id"]
        self.post(office, f"/api/landlords/{user_id}/suspend", {"reason": "Synthetic dispute"})
        self.assertEqual(self.client.request(results[0]["photo_url"])[0], 404)
        self.assertEqual(self.get(self.client, "/api/listings?area=Test+Area")["listings"], [])
        self.assertGreaterEqual(len(self.get(admin, "/api/audit")["audit"]), 3)

    def test_concurrent_acceptance_over_http(self):
        first, second = self.student(), self.student("student2")
        application_ids = [self.apply(first), self.apply(second)]
        landlord_clients = [self.role("landlord"), self.role("landlord")]
        gate = threading.Barrier(2)

        def decide(pair):
            client, key = pair
            gate.wait(timeout=5)
            return client.request(f"/api/applications/{key}/decision", {"decision": "accepted"})[0]

        with ThreadPoolExecutor(2) as workers:
            statuses = list(workers.map(decide, zip(landlord_clients, application_ids)))
        self.assertEqual(sorted(statuses), [200, 409])
        self.assertEqual(len(self.get(landlord_clients[0], "/api/tenancies")["tenancies"]), 1)
        self.assertEqual(sum(len(self.get(student, "/api/tenancies")["tenancies"])
                             for student in [first, second]), 1)

    def test_repair_review_rejection_reschedule_and_withdrawal(self):
        student, landlord, office = self.student(), self.role("landlord"), self.role("office")
        self.accept(landlord, self.apply(student))
        tenancy = self.get(student, "/api/tenancies")["tenancies"][0]["id"]
        first, second = (self.report(student, tenancy, "routine") for _ in range(2))
        review = f"/api/repairs/{first['id']}/action"
        visit = f"/api/repairs/{second['id']}/action"
        self.assertEqual(office.request(review, {"action": "review"})[0], 403)
        self.assertEqual(landlord.request(review, {"action": "start"})[0], 409)
        self.assertEqual(self.post(landlord, review, {"action": "review"})["repair"]["state"], "landlord_review")
        self.assertEqual(self.post(landlord, review, {"action": "reject"})["repair"]["state"], "rejected")
        for offset in (1, 2):
            scheduled = self.post(landlord, visit, {
                "action": "schedule", "scheduled_at": (self.time + timedelta(days=offset)).isoformat()})
            self.assertEqual(scheduled["repair"]["state"], "scheduled")
        self.assertEqual(self.post(student, visit, {"action": "withdraw"})["repair"]["state"], "withdrawn")

    def test_repair_expiries_visibility_and_dashboard(self):
        student, other, landlord, office = self.student(), self.student("student2"), self.role("landlord"), self.role("office")
        self.accept(landlord, self.apply(student))
        tenancy = self.get(student, "/api/tenancies")["tenancies"][0]["id"]
        urgent, routine, scheduled = (self.report(student, tenancy, urgency)
                                      for urgency in ("urgent", "routine", "urgent"))
        self.assertEqual(other.request(urgent["photo_url"])[0], 404)
        self.assertEqual(office.request(urgent["photo_url"])[0], 200)
        self.post(landlord, f"/api/repairs/{scheduled['id']}/action", {
            "action": "schedule", "scheduled_at": (self.time + timedelta(days=3)).isoformat(),
            "contractor": "Test contractor"})
        self.time += timedelta(hours=48) - timedelta(microseconds=1)
        self.assertEqual(repairs.escalate(self.app), 0)
        self.time += timedelta(microseconds=1)
        with ThreadPoolExecutor(2) as workers:
            self.assertEqual(sorted(workers.map(lambda _: repairs.escalate(self.app), range(2))), [0, 1])
        self.time += timedelta(days=5) - timedelta(microseconds=1)
        self.assertEqual(repairs.escalate(self.app), 0)
        self.time += timedelta(microseconds=1)
        self.assertEqual(repairs.escalate(self.app), 1)
        self.assertEqual(repairs.escalate(self.app), 0)
        student, landlord, office = self.student(), self.role("landlord"), self.role("office")
        states = {item["id"]: item["state"] for item in self.get(office, "/api/repairs")["repairs"]}
        self.assertEqual(states, {urgent["id"]: "escalated", routine["id"]: "escalated", scheduled["id"]: "scheduled"})
        run = self.get(office, "/api/dashboard?month=2026-11")
        self.assertEqual(run["repairs"], {"open": 1, "overdue": 2, "closed": 0})
        self.assertEqual(len([n for n in self.get(office, "/api/notifications")["notifications"]
                              if "escalat" in n["subject"].lower()]), 2)
        path = f"/api/repairs/{scheduled['id']}/action"
        self.post(landlord, path, {"action": "start"})
        self.assertEqual(student.request(path, {"action": "confirm"})[0], 409)
        self.post(landlord, path, {"action": "close", "note": "Fixed during test."})
        self.assertEqual(self.post(student, path, {"action": "confirm"})["repair"]["state"], "resolved")


if __name__ == "__main__":
    unittest.main()
