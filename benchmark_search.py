"""Measure search latency for concurrent loopback HTTP requests."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
from time import perf_counter
from urllib.parse import urlencode

from server import Application, Server


AREAS = ("North", "Central", "East", "West", "South")
ROOM_TYPES = ("Single", "Studio", "Shared")
LISTING_COUNT = 500


def populate(app, client_count):
    day = "2026-01-01"
    with app.db() as db:
        host_id = db.execute(
            "INSERT INTO users(name,email,role,verified) VALUES('Host','host@example.test','landlord',1)"
        ).lastrowid
        db.executemany(
            "INSERT INTO properties (id,landlord_id,address,area,created_at) VALUES (?,?,?,?,?)",
            ((i, host_id, f"{i} University Way", AREAS[i % len(AREAS)], day) for i in range(1, LISTING_COUNT + 1)),
        )
        db.executemany(
            "INSERT INTO rooms (id,property_id,capacity,room_type,facilities) VALUES (?,?,?,?,?)",
            ((i, i, i % 2 + 1, ROOM_TYPES[i % len(ROOM_TYPES)], '["Wi-Fi","Desk"]')
             for i in range(1, LISTING_COUNT + 1)),
        )
        db.executemany(
            """INSERT INTO listings (room_id,title,rent,available_from,bills_included,status,created_at)
               VALUES (?,?,?,?,?,'approved',?)""",
            ((i, f"Student room {i}", 100 + i % 180, day, i % 2, day) for i in range(1, LISTING_COUNT + 1)),
        )
        sessions = []
        for i in range(client_count):
            user_id = db.execute(
                "INSERT INTO users(name,email,role,verified) VALUES(?,?,'student',1)",
                (f"Student {i}", f"student{i}@student.example.test"),
            ).lastrowid
            sessions.append(app.create_session(db, user_id))
    return sessions


def run_scenario(address, sessions, *, filtered):
    client_count = len(sessions)
    start = Barrier(client_count + 1)

    def request(idx):
        connection = HTTPConnection(*address, timeout=30)
        try:
            connection.connect()
            path, headers = "/api/listings", {}
            if filtered:
                params = {
                    "area": AREAS[idx % len(AREAS)], "room_type": ROOM_TYPES[idx % len(ROOM_TYPES)],
                    "facility": "Wi-Fi", "max_rent": 230, "available": "2026-11-01",
                }
                path += "?" + urlencode(params)
                headers["Cookie"] = f"rentease_session={sessions[idx]}"
            start.wait(timeout=30)
            started = perf_counter()
            connection.request("GET", path, headers=headers)
            response = connection.getresponse()
            body = response.read()
            elapsed = perf_counter() - started
            if response.status != 200:
                raise RuntimeError(f"Search returned HTTP {response.status}: {body[:200]!r}")
            listings = len(json.loads(body)["listings"])
            if not 0 < listings <= LISTING_COUNT or (not filtered and listings != LISTING_COUNT):
                raise RuntimeError(f"Unexpected listing count: {listings}")
            return elapsed, listings
        except Exception:
            start.abort()
            raise
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=client_count) as pool:
        futures = [pool.submit(request, i) for i in range(client_count)]
        start.wait(timeout=30)
        results = [future.result(timeout=30) for future in futures]
    times = sorted(item[0] for item in results)
    counts = [item[1] for item in results]
    scope = "signed-in, filtered" if filtered else "anonymous, all listings"
    print(f"{scope}: {client_count} HTTP 200 responses, {min(counts)}–{max(counts)} listings per response, "
          f"p95 {times[ceil(client_count * 0.95) - 1]:.3f}s, max {times[-1]:.3f}s")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clients", type=int, default=200)
    args = parser.parse_args()
    if not 1 <= args.clients <= 256:
        parser.error("--clients must be between 1 and 256")
    with TemporaryDirectory() as folder:
        app = Application(Path(folder) / "benchmark.sqlite3", "http://127.0.0.1", demo=True)
        sessions = populate(app, args.clients)
        with Server(("127.0.0.1", 0), app) as http:
            worker = Thread(target=http.serve_forever, daemon=True)
            worker.start()
            try:
                print(f"{LISTING_COUNT} SQLite listings. TCP connections established before each start barrier.")
                run_scenario(http.server_address, sessions, filtered=True)
                run_scenario(http.server_address, sessions, filtered=False)
            finally:
                http.shutdown()
                worker.join()


if __name__ == "__main__":
    main()
