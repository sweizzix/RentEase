"""Properties, moderated listings, applications, and room occupancy."""

import json
import math
import re
import sqlite3
from datetime import date
from threading import Lock

from core import ApiError, audit, file_data, notify, require, stamp


SCHEMA = """
CREATE TABLE IF NOT EXISTS properties (
    id INTEGER PRIMARY KEY,
    landlord_id INTEGER NOT NULL REFERENCES users(id),
    address TEXT NOT NULL,
    area TEXT NOT NULL,
    latitude REAL CHECK (latitude BETWEEN -90 AND 90),
    longitude REAL CHECK (longitude BETWEEN -180 AND 180),
    created_at TEXT NOT NULL,
    CHECK ((latitude IS NULL) = (longitude IS NULL))
);

CREATE TABLE IF NOT EXISTS rooms (
    id INTEGER PRIMARY KEY,
    property_id INTEGER NOT NULL REFERENCES properties(id),
    capacity INTEGER NOT NULL CHECK (typeof(capacity) = 'integer' AND capacity > 0),
    room_type TEXT NOT NULL,
    facilities TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(facilities))
);

CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY,
    room_id INTEGER NOT NULL REFERENCES rooms(id),
    title TEXT NOT NULL,
    rent REAL NOT NULL CHECK (rent > 0),
    available_from TEXT NOT NULL CHECK (date(available_from, '+0 days') IS available_from),
    bills_included INTEGER NOT NULL CHECK (bills_included IN (0, 1)),
    photo_mime TEXT,
    photo_data BLOB,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
    moderation_reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    CHECK ((photo_mime IS NULL) = (photo_data IS NULL))
);

CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY,
    listing_id INTEGER NOT NULL REFERENCES listings(id),
    student_id INTEGER NOT NULL REFERENCES users(id),
    message TEXT NOT NULL,
    start_date TEXT NOT NULL CHECK (date(start_date, '+0 days') IS start_date),
    end_date TEXT NOT NULL CHECK (date(end_date, '+0 days') IS end_date),
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'declined')),
    created_at TEXT NOT NULL,
    decided_at TEXT,
    CHECK (start_date < end_date)
);

CREATE TABLE IF NOT EXISTS tenancies (
    id INTEGER PRIMARY KEY,
    application_id INTEGER UNIQUE REFERENCES applications(id) ON DELETE SET NULL,
    student_id INTEGER NOT NULL REFERENCES users(id),
    room_id INTEGER NOT NULL REFERENCES rooms(id),
    start_date TEXT NOT NULL CHECK (date(start_date, '+0 days') IS start_date),
    end_date TEXT NOT NULL CHECK (date(end_date, '+0 days') IS end_date),
    created_at TEXT NOT NULL,
    CHECK (start_date < end_date)
);

CREATE INDEX IF NOT EXISTS property_landlord ON properties(landlord_id);
CREATE INDEX IF NOT EXISTS room_property ON rooms(property_id);
CREATE INDEX IF NOT EXISTS listing_room ON listings(room_id);
CREATE INDEX IF NOT EXISTS listing_search ON listings(status, available_from, rent);
CREATE INDEX IF NOT EXISTS application_student ON applications(student_id);
CREATE UNIQUE INDEX IF NOT EXISTS application_active_period
    ON applications(listing_id, student_id, start_date, end_date)
    WHERE status IN ('pending', 'accepted');
CREATE INDEX IF NOT EXISTS tenancy_room_period ON tenancies(room_id, start_date, end_date);
CREATE INDEX IF NOT EXISTS tenancy_student ON tenancies(student_id);

-- Occupancy can only grow at a tenancy start. Group events on the same date
-- before summing them so that a checkout never overlaps a same-day check-in.
CREATE VIEW IF NOT EXISTS room_occupancy AS
    WITH events(room_id, day, delta) AS (
        SELECT room_id, start_date, 1 FROM tenancies
        UNION ALL
        SELECT room_id, end_date, -1 FROM tenancies
    ), changes AS (
        SELECT room_id, day, SUM(delta) AS delta
        FROM events GROUP BY room_id, day
    )
    SELECT room_id, day, SUM(delta) OVER (PARTITION BY room_id ORDER BY day) AS occupants
    FROM changes;

-- AFTER triggers include the incoming row in the calculation. ABORT returns
-- its write to the preceding state, even when the writer bypasses the API.
CREATE TRIGGER IF NOT EXISTS tenancy_capacity_insert
AFTER INSERT ON tenancies
WHEN EXISTS (
    SELECT 1
    FROM room_occupancy AS occupancy JOIN rooms AS room ON room.id = occupancy.room_id
    WHERE occupancy.room_id = NEW.room_id
      AND occupancy.day >= NEW.start_date AND occupancy.day < NEW.end_date
      AND occupancy.occupants > room.capacity
)
BEGIN
    SELECT RAISE(ABORT, 'room capacity exceeded');
END;

CREATE TRIGGER IF NOT EXISTS tenancy_capacity_update
AFTER UPDATE OF room_id, start_date, end_date ON tenancies
WHEN EXISTS (
    SELECT 1
    FROM room_occupancy AS occupancy JOIN rooms AS room ON room.id = occupancy.room_id
    WHERE occupancy.room_id = NEW.room_id
      AND occupancy.day >= NEW.start_date AND occupancy.day < NEW.end_date
      AND occupancy.occupants > room.capacity
)
BEGIN
    SELECT RAISE(ABORT, 'room capacity exceeded');
END;

CREATE TRIGGER IF NOT EXISTS room_capacity_reduction
AFTER UPDATE OF capacity ON rooms
WHEN NEW.capacity < OLD.capacity AND EXISTS (
    SELECT 1 FROM room_occupancy
    WHERE room_id = NEW.id AND occupants > NEW.capacity
)
BEGIN
    SELECT RAISE(ABORT, 'room capacity exceeded');
END;
"""

# SQLite cursors hand rows back through the Python interpreter. Serializing this
# short read prevents concurrent full-result searches from competing per row.
_SEARCH_READ_LOCK = Lock()

LISTING_FROM = """
FROM listings AS l
JOIN rooms AS r ON r.id = l.room_id
JOIN properties AS p ON p.id = r.property_id
JOIN users AS u ON u.id = p.landlord_id
"""
PUBLIC_LISTING = "l.status = 'approved' AND u.verified = 1 AND u.suspended = 0"
LISTING_SELECT = """
SELECT l.id, l.title, p.address, p.area, l.rent, r.capacity, r.room_type,
       r.facilities, l.available_from, l.bills_included, p.latitude, p.longitude,
       l.photo_mime IS NOT NULL AS has_photo, u.name AS landlord_name,
       l.status, l.moderation_reason, l.room_id, r.property_id, p.landlord_id,
       l.created_at
""" + LISTING_FROM
APPLICATION_SELECT = """
SELECT a.*, l.title AS listing_title, l.room_id, p.address, p.area,
       p.landlord_id, u.name AS student_name, owner.name AS landlord_name,
       t.id AS tenancy_id
FROM applications AS a
JOIN listings AS l ON l.id = a.listing_id
JOIN rooms AS r ON r.id = l.room_id
JOIN properties AS p ON p.id = r.property_id
JOIN users AS u ON u.id = a.student_id
JOIN users AS owner ON owner.id = p.landlord_id
LEFT JOIN tenancies AS t ON t.application_id = a.id
"""
TENANCY_SELECT = """
SELECT t.*, r.property_id, p.address, p.area, p.landlord_id, r.room_type,
       u.name AS student_name, owner.name AS landlord_name, l.title AS listing_title
FROM tenancies AS t
JOIN rooms AS r ON r.id = t.room_id
JOIN properties AS p ON p.id = r.property_id
JOIN users AS u ON u.id = t.student_id
JOIN users AS owner ON owner.id = p.landlord_id
LEFT JOIN applications AS a ON a.id = t.application_id
LEFT JOIN listings AS l ON l.id = a.listing_id
"""


def _text(value, label, limit, *, optional=False):
    if value is None and optional:
        return ""
    if not isinstance(value, str):
        raise ApiError(400, f"{label} must be text.")
    value = value.strip()
    if (not value and not optional) or len(value) > limit:
        raise ApiError(400, f"Enter {label.lower()} of up to {limit} characters.")
    return value


def _day(value, label):
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError
    except (TypeError, ValueError):
        raise ApiError(400, f"Enter {label.lower()} in YYYY-MM-DD format.") from None
    return value


def _number(value, label, minimum, maximum=None):
    try:
        if isinstance(value, bool):
            raise ValueError
        number = float(value)
        if not math.isfinite(number) or number < minimum or (maximum is not None and number > maximum):
            raise ValueError
    except (TypeError, ValueError, OverflowError):
        raise ApiError(400, f"Enter a valid {label.lower()}.") from None
    return number


def _integer(value, label):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,19}", value):
        value = int(value)
    if type(value) is not int or not 0 < value <= 2**63 - 1:
        raise ApiError(400, f"Enter a positive whole number for {label.lower()}.")
    return value


def _boolean(value, label):
    if type(value) is bool or (type(value) is int and value in (0, 1)):
        return int(value)
    raise ApiError(400, f"Choose yes or no for {label.lower()}.")


def _facilities(value):
    if isinstance(value, str):
        value = [item.strip() for item in value.split(",") if item.strip()]
    if not isinstance(value, list) or len(value) > 40:
        raise ApiError(400, "Provide facilities as a list of up to 40 items.")
    cleaned = {}
    for item in value:
        facility = _text(item, "Facility", 60)
        cleaned.setdefault(facility.casefold(), facility)
    return list(cleaned.values())


def _listing(row, *, public=False):
    result = dict(row)
    result["photo_url"] = f"/api/listings/{row['id']}/photo" if result.pop("has_photo") else None
    result["facilities"] = json.loads(result["facilities"])
    result["bills_included"] = bool(result["bills_included"])
    if public:
        for key in ("status", "moderation_reason", "room_id", "property_id", "landlord_id", "created_at"):
            result.pop(key)
    return result


def _get_listing(db, listing_id):
    return _listing(db.execute(LISTING_SELECT + " WHERE l.id = ?", (listing_id,)).fetchone())


def _published_listings(db, query):
    filters = [PUBLIC_LISTING]
    args = []
    area = query.get("area", "").strip()
    if area:
        filters.append("instr(lower(p.area), lower(?)) > 0")
        args.append(area)
    max_rent = query.get("max_rent", "").strip()
    if max_rent:
        filters.append("l.rent <= ?")
        args.append(_number(max_rent, "maximum rent", 0))
    room_type = query.get("room_type", "").strip()
    if room_type:
        filters.append("lower(r.room_type) = lower(?)")
        args.append(room_type)
    for facility in _facilities(query.get("facility", "")):
        filters.append("EXISTS (SELECT 1 FROM json_each(r.facilities) WHERE lower(value) = lower(?))")
        args.append(facility)
    available = query.get("available", "").strip()
    if available:
        available = _day(available, "Availability date")
        filters.append("""
            l.available_from <= ? AND r.capacity > (
                SELECT COUNT(*) FROM tenancies AS t
                WHERE t.room_id = r.id AND t.start_date <= ? AND t.end_date > ?
            )
        """)
        args.extend((available, available, available))
    sql = LISTING_SELECT + " WHERE " + " AND ".join(filters) + " ORDER BY l.created_at DESC, l.id DESC"
    return {"listings": [_listing(row, public=True) for row in db.execute(sql, args)]}


def _landlord_state(db, user):
    state = db.execute("SELECT verified, suspended FROM users WHERE id = ?", (user["id"],)).fetchone()
    if not state or state["suspended"]:
        raise ApiError(403, "Your landlord account is suspended.")
    return state


def _create_property(db, user, data):
    _landlord_state(db, user)
    area = _text(data.get("area"), "Area", 100)
    address = _text(data.get("address"), "Address", 250)
    latitude, longitude = data.get("latitude"), data.get("longitude")
    if latitude in (None, "") and longitude in (None, ""):
        latitude = longitude = None
    else:
        latitude = _number(latitude, "latitude", -90, 90)
        longitude = _number(longitude, "longitude", -180, 180)
    cursor = db.execute(
        """INSERT INTO properties (landlord_id, address, area, latitude, longitude, created_at)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (user["id"], address, area, latitude, longitude, stamp()),
    )
    row = db.execute("SELECT * FROM properties WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return {"property": dict(row)}


def _create_listing(db, user, data):
    if not _landlord_state(db, user)["verified"]:
        raise ApiError(403, "The housing office must verify your account before you submit a listing.")
    property_id = _integer(data.get("property_id"), "Property")
    owned = db.execute(
        "SELECT 1 FROM properties WHERE id = ? AND landlord_id = ?", (property_id, user["id"])
    ).fetchone()
    if not owned:
        raise ApiError(404, "Property not found.")
    title = _text(data.get("title"), "Listing title", 150)
    rent = _number(data.get("rent"), "Rent", 0)
    if not rent:
        raise ApiError(400, "Enter a rent greater than zero.")
    available_from = _day(data.get("available_from"), "Availability date")
    bills_included = _boolean(data.get("bills_included", False), "Bills included")
    photo_mime = photo = None
    if data.get("photo"):
        photo_mime, photo = file_data(data["photo"], images_only=True)
    if data.get("room_id") is None:
        capacity = _integer(data.get("capacity"), "Capacity")
        room_type = _text(data.get("room_type"), "Room type", 80)
        facilities = _facilities(data.get("facilities", []))
        room_id = db.execute(
            "INSERT INTO rooms (property_id, capacity, room_type, facilities) VALUES (?, ?, ?, ?)",
            (property_id, capacity, room_type, json.dumps(facilities, ensure_ascii=False)),
        ).lastrowid
    else:
        room_id = _integer(data["room_id"], "Room")
        if db.execute("SELECT 1 FROM rooms WHERE id = ? AND property_id = ?", (room_id, property_id)).fetchone() is None:
            raise ApiError(404, "Room not found.")
    listing_id = db.execute(
        """INSERT INTO listings (room_id, title, rent, available_from, bills_included,
                                 photo_mime, photo_data, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (room_id, title, rent, available_from, bills_included, photo_mime, photo, stamp()),
    ).lastrowid
    return {"listing": _get_listing(db, listing_id)}


def _moderate(db, user, listing_id, data):
    approved = _boolean(data.get("approved"), "Approval")
    reason = _text(data.get("reason"), "Moderation reason", 500, optional=bool(approved))
    row = db.execute(
        "SELECT l.status, u.verified, u.suspended, p.landlord_id, l.title" + LISTING_FROM + " WHERE l.id = ?",
        (listing_id,),
    ).fetchone()
    if not row:
        raise ApiError(404, "Listing not found.")
    if approved and (not row["verified"] or row["suspended"]):
        raise ApiError(409, "Only listings from verified, active landlords can be approved.")
    status = "approved" if approved else "rejected"
    if row["status"] != status:
        db.execute("UPDATE listings SET status = ?, moderation_reason = ? WHERE id = ?", (status, reason, listing_id))
        audit(db, user["id"], f"listing.{status}", f"listing:{listing_id}", reason)
        details = f" {reason}" if reason else ""
        notify(db, row["landlord_id"], f"Listing {status}", f"Your listing “{row['title']}” was {status}.{details}")
    return {"listing": _get_listing(db, listing_id)}


def _apply(db, user, data):
    listing_id = _integer(data.get("listing_id"), "Listing")
    start = _day(data.get("start_date"), "Start date")
    end = _day(data.get("end_date"), "End date")
    if start >= end:
        raise ApiError(400, "The end date must be after the start date.")
    message = _text(data.get("message"), "Application message", 750)
    listing = db.execute(
        "SELECT l.available_from" + LISTING_FROM + " WHERE l.id = ? AND " + PUBLIC_LISTING,
        (listing_id,),
    ).fetchone()
    if not listing:
        raise ApiError(404, "Listing not found.")
    if start < listing["available_from"]:
        raise ApiError(400, "The start date must be on or after the listing's availability date.")
    try:
        cursor = db.execute(
            """INSERT INTO applications (listing_id, student_id, message, start_date, end_date, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (listing_id, user["id"], message, start, end, stamp()),
        )
    except sqlite3.IntegrityError as error:
        if error.sqlite_errorcode != sqlite3.SQLITE_CONSTRAINT_UNIQUE:
            raise
        raise ApiError(409, "You already have an application for this listing and date range.") from None
    return {"application": _get_application(db, cursor.lastrowid)}


def _get_application(db, application_id):
    row = db.execute(APPLICATION_SELECT + " WHERE a.id = ?", (application_id,)).fetchone()
    return dict(row) if row else None


def _decide(db, user, application_id, data):
    _landlord_state(db, user)
    decision = data.get("decision")
    if decision not in ("accepted", "declined"):
        raise ApiError(400, "Choose whether to accept or decline the application.")
    application = _get_application(db, application_id)
    if not application or application["landlord_id"] != user["id"]:
        raise ApiError(404, "Application not found.")
    if application["status"] == decision:
        return {"application": application}
    if application["status"] != "pending":
        raise ApiError(409, "This application already has a decision.")
    decided_at = stamp()
    if decision == "accepted":
        published = db.execute(
            "SELECT 1" + LISTING_FROM + " WHERE l.id = ? AND " + PUBLIC_LISTING,
            (application["listing_id"],),
        ).fetchone()
        if not published:
            raise ApiError(409, "The listing must be published before you can accept applications.")
        try:
            db.execute(
                """INSERT INTO tenancies (application_id, student_id, room_id, start_date, end_date, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (application_id, application["student_id"], application["room_id"],
                 application["start_date"], application["end_date"], decided_at),
            )
        except sqlite3.IntegrityError as error:
            if str(error) != "room capacity exceeded":
                raise
            raise ApiError(409, "The room is at capacity for part of this date range.") from None
    db.execute(
        "UPDATE applications SET status = ?, decided_at = ? WHERE id = ?",
        (decision, decided_at, application_id),
    )
    notify(
        db, application["student_id"], f"Application {decision}",
        f"Your application for “{application['listing_title']}” was {decision}.",
    )
    return {"application": _get_application(db, application_id)}


def _photo(app, db, listing_id, user):
    row = db.execute(
        "SELECT l.photo_mime, l.photo_data, p.landlord_id, (" + PUBLIC_LISTING + ") AS public"
        + LISTING_FROM + " WHERE l.id = ?",
        (listing_id,),
    ).fetchone()
    if not row or not row["photo_data"]:
        raise ApiError(404, "Photo not found.")
    can_review = user and not user["suspended"] and (
        user["id"] == row["landlord_id"] or user["role"] in ("office", "admin")
    )
    if not row["public"] and not can_review:
        raise ApiError(404, "Photo not found.")
    return app.file(row["photo_mime"], row["photo_data"])


def _scoped_rows(db, user, sql, student_column, date_column, alias):
    scope = {
        "student": (f" WHERE {student_column} = ?", (user["id"],)),
        "landlord": (" WHERE p.landlord_id = ?", (user["id"],)),
    }
    where, args = scope.get(user["role"], ("", ()))
    order = f" ORDER BY {date_column} DESC, {alias}.id DESC"
    return [dict(row) for row in db.execute(sql + where + order, args)]


def handle(app, method, path, query, data, user):
    """Dispatch the housing API or return None for another domain."""
    if method == "GET":
        if path == "/api/listings":
            with _SEARCH_READ_LOCK, app.db() as db:
                return _published_listings(db, query)
        if photo := re.fullmatch(r"/api/listings/([0-9]{1,19})/photo", path):
            with app.db() as db:
                return _photo(app, db, _integer(photo[1], "Listing"), user)
        if path == "/api/properties":
            require(user, "landlord")
            with app.db() as db:
                rows = db.execute("SELECT * FROM properties WHERE landlord_id = ? ORDER BY id DESC", (user["id"],))
                return {"properties": [dict(row) for row in rows]}
        if path in ("/api/my-listings", "/api/moderation"):
            with app.db() as db:
                if path == "/api/my-listings":
                    require(user, "landlord")
                    where, args = " WHERE p.landlord_id = ?", (user["id"],)
                    order = " ORDER BY l.created_at DESC, l.id DESC"
                else:
                    require(user, "office", "admin")
                    where, args = "", ()
                    order = " ORDER BY (l.status = 'pending') DESC, l.created_at DESC, l.id DESC"
                rows = db.execute(LISTING_SELECT + where + order, args)
                return {"listings": [_listing(row) for row in rows]}
        if path == "/api/applications":
            require(user, "student", "landlord", "office", "admin")
            with app.db() as db:
                rows = _scoped_rows(db, user, APPLICATION_SELECT, "a.student_id", "a.created_at", "a")
                return {"applications": rows}
        if path == "/api/tenancies":
            require(user, "student", "landlord", "office", "admin")
            with app.db() as db:
                rows = _scoped_rows(db, user, TENANCY_SELECT, "t.student_id", "t.start_date", "t")
                return {"tenancies": rows}
    if method == "POST":
        if path == "/api/properties":
            require(user, "landlord")
            with app.db() as db:
                db.execute("BEGIN IMMEDIATE")
                return _create_property(db, user, data)
        if path == "/api/listings":
            require(user, "landlord")
            with app.db() as db:
                db.execute("BEGIN IMMEDIATE")
                return _create_listing(db, user, data)
        if path == "/api/applications":
            require(user, "student")
            with app.db() as db:
                db.execute("BEGIN IMMEDIATE")
                return _apply(db, user, data)
        if moderation := re.fullmatch(r"/api/listings/([0-9]{1,19})/moderate", path):
            require(user, "office", "admin")
            with app.db() as db:
                db.execute("BEGIN IMMEDIATE")
                return _moderate(db, user, _integer(moderation[1], "Listing"), data)
        if application := re.fullmatch(r"/api/applications/([0-9]{1,19})/decision", path):
            require(user, "landlord")
            with app.db() as db:
                db.execute("BEGIN IMMEDIATE")
                return _decide(db, user, _integer(application[1], "Application"), data)
    return None
