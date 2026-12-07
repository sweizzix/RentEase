"""Local OpenID Connect test issuer and relying-party callback.

This issuer represents the university during development. Its student identities
are explicitly enabled for the synthetic demo and cannot create staff accounts.
"""
import base64
import hashlib
import hmac
import json
import secrets
from urllib.parse import urlencode

from core import ApiError, token_hash


ACCOUNTS = {"student1": ("Leen Ahmad", "leen@student.example.test"),
            "student2": ("Omar Khaled", "omar@student.example.test")}
CLIENT_ID = "rentease"


def b64(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def challenge(verifier):
    return b64(hashlib.sha256(verifier.encode()).digest())


def jwt_encode(claims, key):
    head = b64(b'{"typ":"JWT","alg":"HS256"}')
    payload = b64(json.dumps(claims, separators=(",", ":")).encode())
    signature = b64(hmac.digest(key, f"{head}.{payload}".encode(), "sha256"))
    return f"{head}.{payload}.{signature}"


def jwt_verify(token, key, expected, now):
    header, payload, signature = token.split(".")
    calculated = b64(hmac.digest(key, f"{header}.{payload}".encode(), "sha256"))
    if not hmac.compare_digest(signature, calculated):
        raise ApiError(400, "Student identity signature could not be verified.")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    if any(claims.get(key) != value for key, value in expected.items()) or claims.get("exp", 0) <= now:
        raise ApiError(400, "The student identity response expired or did not match this sign-in.")
    return claims


def start(app, account):
    if account not in ACCOUNTS or not app.demo:
        raise ApiError(404, "This student test account is unavailable.")
    state, binding, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(4))
    args = {"account": account, "client_id": CLIENT_ID, "response_type": "code",
            "scope": "openid profile email", "redirect_uri": app.origin + "/oidc/callback",
            "state": state, "nonce": nonce, "code_challenge": challenge(verifier),
            "code_challenge_method": "S256"}
    with app.db() as db:
        db.execute("DELETE FROM oidc_flows WHERE expires < ?", (app.timestamp(),))
        db.execute("DELETE FROM oidc_codes WHERE expires < ?", (app.timestamp(),))
        db.execute("INSERT INTO oidc_flows VALUES(?,?,?,?,?)",
                   (token_hash(state), token_hash(binding), nonce, verifier, app.timestamp() + 300))
    return "/test-idp/authorize?" + urlencode(args), binding


def authorize(app, args):
    redirect_uri = app.origin + "/oidc/callback"
    account = args.get("account")
    required = {"client_id": CLIENT_ID, "response_type": "code",
                "redirect_uri": redirect_uri, "code_challenge_method": "S256"}
    if (not app.demo or account not in ACCOUNTS or
            any(args.get(key) != value for key, value in required.items()) or
            not all(args.get(key) for key in ("state", "nonce", "code_challenge")) or
            "openid" not in args.get("scope", "").split()):
        raise ApiError(400, "Invalid test identity authorization request.")
    code = secrets.token_urlsafe(36)
    with app.db() as db:
        db.execute("INSERT INTO oidc_codes VALUES(?,?,?,?,?,?)",
                   (token_hash(code), account, args["nonce"], args["code_challenge"],
                    redirect_uri, app.timestamp() + 120))
    return redirect_uri + "?" + urlencode({"code": code, "state": args["state"]})


def exchange(app, db, data):
    if (not app.demo or data.get("grant_type") != "authorization_code" or
            data.get("client_id") != CLIENT_ID or
            data.get("redirect_uri") != app.origin + "/oidc/callback" or
            not isinstance(data.get("code"), str) or not isinstance(data.get("code_verifier"), str)):
        raise ApiError(400, "Invalid authorization code exchange.")
    key = token_hash(data["code"])
    code = db.execute("SELECT * FROM oidc_codes WHERE code_hash=?", (key,)).fetchone()
    if (not code or code["expires"] <= app.timestamp() or
            not hmac.compare_digest(code["challenge"], challenge(data["code_verifier"]))):
        raise ApiError(400, "The authorization code is invalid, expired or already used.")
    db.execute("DELETE FROM oidc_codes WHERE code_hash=?", (key,))
    name, email = ACCOUNTS[code["account"]]
    claims = {"iss": app.origin + "/test-idp", "aud": CLIENT_ID, "sub": code["account"],
              "nonce": code["nonce"], "exp": app.timestamp() + 120,
              "iat": app.timestamp(), "email": email, "email_verified": True, "name": name}
    return {"id_token": jwt_encode(claims, app.signing_key), "token_type": "Bearer",
            "access_token": secrets.token_urlsafe(32), "expires_in": 120}


def callback(app, args, binding):
    state, code = args.get("state"), args.get("code")
    if not app.demo or not state or not code or not binding:
        raise ApiError(400, "Start the student sign-in again.")
    with app.db() as db:
        db.execute("BEGIN IMMEDIATE")
        flow = db.execute("SELECT * FROM oidc_flows WHERE state_hash=?", (token_hash(state),)).fetchone()
        if (not flow or flow["expires"] <= app.timestamp() or
                not hmac.compare_digest(flow["binding_hash"], token_hash(binding))):
            raise ApiError(400, "The student sign-in is invalid or has expired.")
        db.execute("DELETE FROM oidc_flows WHERE state_hash=?", (token_hash(state),))
        result = exchange(app, db, {"grant_type": "authorization_code", "code": code,
                                   "code_verifier": flow["verifier"], "client_id": CLIENT_ID,
                                   "redirect_uri": app.origin + "/oidc/callback"})
        claims = jwt_verify(result["id_token"], app.signing_key,
                            {"iss": app.origin + "/test-idp", "aud": CLIENT_ID,
                             "nonce": flow["nonce"], "email_verified": True}, app.timestamp())
        db.execute("INSERT OR IGNORE INTO users(name,email,role) VALUES(?,?,'student')",
                   (claims["name"], claims["email"]))
        user = db.execute("SELECT id, role FROM users WHERE email=?", (claims["email"],)).fetchone()
        if user["role"] != "student":
            raise ApiError(403, "This address is reserved.")
        return app.create_session(db, user["id"])
