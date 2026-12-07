"""Repair reporting, visit scheduling, and deadline escalation."""

import re
from datetime import datetime, timedelta, timezone

from core import ApiError, audit, file_data, notify, require


SCHEMA = """
CREATE TABLE IF NOT EXISTS repairs (
    id INTEGER PRIMARY KEY,
    tenancy_id INTEGER NOT NULL REFERENCES tenancies(id),
    category TEXT NOT NULL,
    urgency TEXT NOT NULL CHECK (urgency IN ('urgent', 'routine')),
    description TEXT NOT NULL,
    photo_mime TEXT,
    photo_blob BLOB,
    state TEXT NOT NULL CHECK (state IN (
        'reported', 'landlord_review', 'scheduled', 'in_repair',
        'resolved', 'rejected', 'withdrawn', 'escalated'
    )),
    created_at TEXT NOT NULL,
    deadline_at TEXT NOT NULL,
    scheduled_at TEXT,
    contractor TEXT,
    close_note TEXT,
    closed_at TEXT,
    resolved_at TEXT,
    escalated_at TEXT,
    updated_at TEXT NOT NULL,
    CHECK ((photo_mime IS NULL) = (photo_blob IS NULL))
);
CREATE INDEX IF NOT EXISTS repairs_tenancy ON repairs(tenancy_id);
CREATE INDEX IF NOT EXISTS repairs_pending_deadline ON repairs(deadline_at)
    WHERE state IN ('reported', 'landlord_review');
"""

DEADLINES = {"urgent": timedelta(hours=48), "routine": timedelta(days=7)}
TRANSITIONS = {
    "review": ("landlord", {"reported"}, "landlord_review"),
    "reject": ("landlord", {"landlord_review"}, "rejected"),
    "schedule": ("landlord", {"reported", "landlord_review", "scheduled"}, "scheduled"),
    "start": ("landlord", {"scheduled"}, "in_repair"),
    "close": ("landlord", {"in_repair"}, "in_repair"),
    "confirm": ("student", {"in_repair"}, "resolved"),
    "withdraw": ("student", {"scheduled"}, "withdrawn"),
}
REPAIR_FIELDS = """
    repair.id, repair.tenancy_id, repair.category, repair.urgency,
    repair.description, repair.state, repair.created_at, repair.deadline_at,
    repair.scheduled_at, repair.contractor, repair.close_note, repair.closed_at,
    repair.resolved_at, repair.escalated_at, repair.updated_at,
    repair.photo_mime IS NOT NULL AS has_photo,
    tenancy.student_id, room.id AS room_id, property.id AS property_id,
    student.name AS student_name, landlord.id AS landlord_id,
    landlord.name AS landlord_name
"""
REPAIR_JOINS = """
    FROM repairs AS repair
    JOIN tenancies AS tenancy ON tenancy.id = repair.tenancy_id
    JOIN rooms AS room ON room.id = tenancy.room_id
    JOIN properties AS property ON property.id = room.property_id
    JOIN users AS student ON student.id = tenancy.student_id
    JOIN users AS landlord ON landlord.id = property.landlord_id
"""
SCOPE = {
    "student": "tenancy.student_id = ?",
    "landlord": "property.landlord_id = ?",
}


def _timestamp(value):
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds")


def _text(data, key, limit, optional=False):
    value = data.get(key)
    if value is None and optional:
        return None
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ApiError(400, f"{key} must contain 1–{limit} characters.")
    return value.strip()


def _visit_time(data, now):
    value = data.get("scheduled_at")
    try:
        scheduled = datetime.fromisoformat(value)
        if scheduled.utcoffset() is None:
            raise ValueError
        scheduled = scheduled.astimezone(timezone.utc)
    except (OverflowError, TypeError, ValueError):
        raise ApiError(400, "Enter a valid visit date and time with a timezone.") from None
    if scheduled <= now:
        raise ApiError(400, "The repair visit must be scheduled for a future time.")
    return _timestamp(scheduled)


def _item(row):
    result = dict(row)
    result["photo_url"] = f"/api/repairs/{row['id']}/photo" if result.pop("has_photo") else None
    return result


def _scoped_repairs(db, user, repair_id=None, include_photo=False):
    fields = REPAIR_FIELDS
    if include_photo:
        fields += ", repair.photo_mime, repair.photo_blob"
    params = []
    conditions = ["1 = 1"]
    if user["role"] in SCOPE:
        conditions.append(SCOPE[user["role"]])
        params.append(user["id"])
    if repair_id is not None:
        conditions.append("repair.id = ?")
        params.append(repair_id)
    return db.execute(
        f"SELECT {fields} {REPAIR_JOINS} WHERE {' AND '.join(conditions)} "
        "ORDER BY repair.created_at DESC, repair.id DESC",
        params,
    )


def _find(db, user, repair_id, include_photo=False):
    row = _scoped_repairs(db, user, repair_id, include_photo).fetchone()
    if row is None:
        raise ApiError(404, "Repair request not found.")
    return row


def _report(app, data, user):
    require(user, "student")
    tenancy_id = data.get("tenancy_id")
    if type(tenancy_id) is not int or not 0 < tenancy_id <= 2**63 - 1:
        raise ApiError(400, "Select a tenancy.")
    category = _text(data, "category", 80)
    description = _text(data, "description", 3000)
    urgency = data.get("urgency")
    if urgency not in ("urgent", "routine"):
        raise ApiError(400, "Select urgent or routine.")
    mime, content = None, None
    if data.get("photo") is not None:
        mime, content = file_data(data["photo"], images_only=True)
    with app.db() as db:
        db.execute("BEGIN IMMEDIATE")
        now = app.now().astimezone(timezone.utc)
        current_date = now.date().isoformat()
        tenancy = db.execute(
            """SELECT property.landlord_id
               FROM tenancies AS tenancy
               JOIN rooms AS room ON room.id = tenancy.room_id
               JOIN properties AS property ON property.id = room.property_id
               WHERE tenancy.id = ? AND student_id = ?
                 AND start_date <= ? AND end_date > ?""",
            (tenancy_id, user["id"], current_date, current_date),
        ).fetchone()
        if tenancy is None:
            raise ApiError(403, "You can report a repair for a current tenancy you hold.")
        repair_id = db.execute(
            """INSERT INTO repairs (
                   tenancy_id, category, urgency, description, photo_mime,
                   photo_blob, state, created_at, deadline_at, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?, 'reported', ?, ?, ?)""",
            (
                tenancy_id, category, urgency, description, mime, content,
                _timestamp(now), _timestamp(now + DEADLINES[urgency]), _timestamp(now),
            ),
        ).lastrowid
        notify(db, tenancy["landlord_id"], "New repair request", f"Repair #{repair_id} was reported ({urgency}).")
        audit(db, user["id"], "repair.reported", f"repair:{repair_id}", urgency)
        return {"repair": _item(_find(db, user, repair_id))}


def _change(app, data, user, repair_id):
    require(user, "student", "landlord")
    action = data.get("action")
    if not isinstance(action, str) or action not in TRANSITIONS:
        raise ApiError(400, "Select a repair action.")
    role, allowed_states, next_state = TRANSITIONS[action]
    require(user, role)
    with app.db() as db:
        db.execute("BEGIN IMMEDIATE")
        repair = _find(db, user, repair_id)
        if repair["state"] not in allowed_states:
            raise ApiError(409, "This action is unavailable in the current repair state.")
        now = app.now()
        timestamp = _timestamp(now)
        if repair["state"] in ("reported", "landlord_review") and timestamp >= repair["deadline_at"]:
            raise ApiError(409, "The scheduling deadline has passed. The repair is due for escalation.")

        if action == "schedule":
            visit = _visit_time(data, now)
            contractor = _text(data, "contractor", 120, optional=True)
            db.execute(
                "UPDATE repairs SET scheduled_at = ?, contractor = ? WHERE id = ?",
                (visit, contractor, repair_id),
            )
        elif action == "close":
            if repair["closed_at"]:
                raise ApiError(409, "The repair is waiting for tenant confirmation.")
            note = _text(data, "note", 3000)
            db.execute(
                "UPDATE repairs SET close_note = ?, closed_at = ? WHERE id = ?",
                (note, timestamp, repair_id),
            )
        elif action == "confirm":
            if not repair["closed_at"]:
                raise ApiError(409, "The landlord must record the fix before you can confirm it.")
            db.execute("UPDATE repairs SET resolved_at = ? WHERE id = ?", (timestamp, repair_id))

        db.execute(
            "UPDATE repairs SET state = ?, updated_at = ? WHERE id = ?",
            (next_state, timestamp, repair_id),
        )
        _notify_change(db, repair, action)
        audit(db, user["id"], f"repair.{action}", f"repair:{repair_id}", next_state)
        return {"repair": _item(_find(db, user, repair_id))}


def _notify_change(db, repair, action):
    repair_id = repair["id"]
    messages = {
        "review": ("Repair under review", f"The landlord is reviewing repair #{repair_id}."),
        "reject": ("Repair rejected", f"The landlord rejected repair #{repair_id}."),
        "schedule": ("Repair visit scheduled", f"A visit for repair #{repair_id} has been scheduled or updated."),
        "start": ("Repair started", f"Work has started on repair #{repair_id}."),
        "close": ("Confirm your repair", f"The landlord recorded a fix for repair #{repair_id}. Please confirm it."),
        "confirm": ("Repair confirmed", f"The tenant confirmed the fix for repair #{repair_id}."),
        "withdraw": ("Repair withdrawn", f"The tenant withdrew repair #{repair_id}."),
    }
    recipient = repair["landlord_id"] if action in ("confirm", "withdraw") else repair["student_id"]
    notify(db, recipient, *messages[action])


def escalate(app, now=None):
    """Escalate due requests once and notify the office within the same transaction."""
    with app.db() as db:
        db.execute("BEGIN IMMEDIATE")
        timestamp = _timestamp(app.now() if now is None else now)
        due = db.execute(
            f"""SELECT repair.id, repair.urgency, property.landlord_id, tenancy.student_id
                {REPAIR_JOINS}
                WHERE repair.state IN ('reported', 'landlord_review') AND repair.deadline_at <= ?
                ORDER BY repair.deadline_at, repair.id""",
            (timestamp,),
        ).fetchall()
        if not due:
            return 0
        office_users = [row["id"] for row in db.execute(
            "SELECT id FROM users WHERE role = 'office' AND suspended = 0"
        )]
        for repair in due:
            repair_id = repair["id"]
            db.execute(
                "UPDATE repairs SET state = 'escalated', escalated_at = ?, updated_at = ? WHERE id = ?",
                (timestamp, timestamp, repair_id),
            )
            message = f"Repair #{repair_id} ({repair['urgency']}) missed its scheduling deadline."
            for recipient in [*office_users, repair["landlord_id"], repair["student_id"]]:
                notify(db, recipient, "Repair escalated", message)
            audit(db, None, "repair.escalated", f"repair:{repair_id}", repair["urgency"])
        return len(due)


def handle(app, method, path, query, data, user):
    if path == "/api/repairs":
        if method == "GET":
            require(user, "student", "landlord", "office", "admin")
            with app.db() as db:
                return {"repairs": [_item(row) for row in _scoped_repairs(db, user)]}
        if method == "POST":
            return _report(app, data, user)

    match = re.fullmatch(r"/api/repairs/([0-9]{1,19})/(action|photo)", path)
    if not match:
        return None
    repair_id = int(match[1])
    if not 0 < repair_id <= 2**63 - 1:
        raise ApiError(404, "Repair request not found.")
    if method == "POST" and match[2] == "action":
        return _change(app, data, user, repair_id)
    if method == "GET" and match[2] == "photo":
        require(user, "student", "landlord", "office", "admin")
        with app.db() as db:
            row = _find(db, user, repair_id, include_photo=True)
            if row["photo_blob"] is None:
                raise ApiError(404, "This repair has no photo.")
            return app.file(row["photo_mime"], row["photo_blob"])
    return None
