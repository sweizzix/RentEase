"""Shared HTTP domain helpers and persistence primitives."""
import base64
import binascii
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timezone


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def require(user, *roles):
    if user is None:
        raise ApiError(401, "Sign in to continue.")
    if roles and user["role"] not in roles:
        raise ApiError(403, "Your account does not have access to this action.")
    return user


def utcnow():
    return datetime.now(timezone.utc)


def stamp():
    return utcnow().isoformat(timespec="seconds")


def password_hash(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    return salt.hex() + ":" + digest.hex()


def check_password(password, encoded):
    if not isinstance(password, str) or len(password) > 256 or not encoded:
        return False
    salt_hex, digest = encoded.split(":")
    calculated = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=16384, r=8, p=1)
    return hmac.compare_digest(calculated.hex(), digest)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def file_data(data_url, images_only=True):
    if not isinstance(data_url, str) or len(data_url) > 3_000_100:
        raise ApiError(400, "Attach a file of up to 2 MB.")
    match = re.fullmatch(r"data:(image/jpeg|image/png|image/webp|application/pdf);base64,([A-Za-z0-9+/=]+)", data_url)
    if not match:
        raise ApiError(400, "Use a JPEG, PNG, WebP or supported PDF file.")
    mime, encoded = match.groups()
    try:
        content = base64.b64decode(encoded, validate=True)
    except binascii.Error as error:
        raise ApiError(400, "Invalid file encoding.") from error
    signatures = {
        "image/jpeg": content.startswith(b"\xff\xd8\xff"),
        "image/png": content.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/webp": content[:4] == b"RIFF" and content[8:12] == b"WEBP",
        "application/pdf": content.startswith(b"%PDF-"),
    }
    if len(content) > 2_000_000 or not signatures[mime] or (images_only and mime == "application/pdf"):
        raise ApiError(400, "The file type or size is not supported.")
    return mime, content


def notify(db, user_id, subject, message):
    db.execute(
        "INSERT INTO notifications(user_id,subject,message,created_at) VALUES(?,?,?,?)",
        (user_id, subject, message, stamp()),
    )


def audit(db, user_id, action, target, detail=""):
    db.execute(
        "INSERT INTO audit_entries(actor_id,action,target,detail,created_at) VALUES(?,?,?,?,?)",
        (user_id, action, str(target), detail, stamp()),
    )
