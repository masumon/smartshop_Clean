"""SmartShop POS online API — authentication (Step 7).

JWT (PyJWT, HS256, 1-hour expiry, claims ``sub``/``role``) verified
against ``api_users`` bcrypt hashes in the separate online DB. Nothing
here touches the local POS database or ABO.

Public helpers (usable without Flask):
    hash_password, check_password, create_token, decode_token,
    get_api_user, login_user

Flask helpers (need an app with ONLINE_DB_PATH /
ONLINE_API_JWT_SECRET config):
    require_auth, require_roles, get_current_user
"""

import functools
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from flask import current_app, g, jsonify, request

from . import get_conn

TOKEN_TTL = timedelta(hours=1)
ALGORITHM = "HS256"


class AuthError(Exception):
    """Authentication/authorization failure carrying an HTTP status."""

    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# Passwords (bcrypt, via the bcrypt package already in requirements.txt)
# ---------------------------------------------------------------------------

def hash_password(password):
    """Return a bcrypt hash string for *password* (never log it)."""
    if not isinstance(password, str) or not password:
        raise ValueError("password must be a non-empty string")
    return bcrypt.hashpw(password.encode("utf-8"),
                         bcrypt.gensalt()).decode("utf-8")


def check_password(password, stored_hash):
    """Constant-time-ish bcrypt check; False for any bad/missing hash."""
    if not isinstance(password, str) or not password or not stored_hash:
        return False
    try:
        if isinstance(stored_hash, str):
            stored_hash = stored_hash.encode("utf-8")
        return bcrypt.checkpw(password.encode("utf-8"), stored_hash)
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------------------
# JWT
# ---------------------------------------------------------------------------

def create_token(username, role, secret, expires_in=TOKEN_TTL):
    """Signed HS256 token: claims sub (username), role, iat, exp (1h)."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "role": role,
        "iat": now,
        "exp": now + expires_in,
    }
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


# Backwards-friendly alias.
create_access_token = create_token


def decode_token(token, secret):
    """Decode + verify a token; raises AuthError(401) on any failure."""
    try:
        return jwt.decode(token, secret, algorithms=[ALGORITHM],
                          options={"require": ["exp", "iat", "sub"]})
    except jwt.ExpiredSignatureError:
        raise AuthError(401, "token_expired",
                        "Token has expired; please log in again.")
    except jwt.InvalidTokenError:
        raise AuthError(401, "invalid_token", "Invalid token.")


# ---------------------------------------------------------------------------
# api_users lookup (column-adaptive: password_hash, else password)
# ---------------------------------------------------------------------------

def get_api_user(db_path, username):
    """Return {'id','username','role','password_hash'} or None.

    Inactive users (is_active = 0, when the column exists) cannot log in.
    The password hash is returned here only so login can verify it; it is
    never sent in any API response.
    """
    if not username:
        return None
    conn = get_conn(db_path)
    try:
        cols = {r[1] for r in conn.execute(
            "PRAGMA table_info(api_users)").fetchall()}
        if not cols:
            return None
        pw_col = "password_hash" if "password_hash" in cols else (
            "password" if "password" in cols else None)
        if pw_col is None:
            return None
        select = "id, username, %s AS password_hash" % pw_col
        if "role" in cols:
            select += ", role"
        row = conn.execute(
            "SELECT %s FROM api_users WHERE username = ?" % select,
            (username,)).fetchone()
        if row is None:
            return None
        user = dict(row)
        user.setdefault("role", "Viewer")
        if "is_active" in cols:
            active = conn.execute(
                "SELECT is_active FROM api_users WHERE username = ?",
                (username,)).fetchone()
            if active is not None and active[0] == 0:
                return None
        return user
    finally:
        conn.close()


def login_user(db_path, username, password, secret):
    """Verify credentials; return {'token','user'} or None (no enumeration).

    Returns None for unknown users, inactive users and wrong passwords —
    the caller maps every None to the same 401.
    """
    if not username or not password:
        return None
    user = get_api_user(db_path, username)
    if user is None:
        return None
    if not check_password(password, user.get("password_hash")):
        return None
    # Roles are stored lowercase in the online schema
    # ('owner'/'admin'/'manager'/'viewer'); tokens carry that form.
    role = (user.get("role") or "viewer").lower()
    token = create_token(username, role, secret)
    return {"token": token,
            "user": {"username": username, "role": role}}


# ---------------------------------------------------------------------------
# Flask decorators
# ---------------------------------------------------------------------------

def _secret():
    secret = current_app.config.get("ONLINE_API_JWT_SECRET")
    if not secret:
        raise AuthError(401, "invalid_token",
                        "API is not configured with a signing secret.")
    return secret


def get_current_user():
    """The authenticated api user for this request (or None)."""
    return getattr(g, "api_user", None)


def _authenticate_request():
    """Parse + verify the Bearer token; store user on ``g`` or raise 401."""
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise AuthError(401, "unauthorized",
                        "Missing or malformed Authorization header.")
    token = auth[7:].strip()
    if not token:
        raise AuthError(401, "unauthorized",
                        "Missing or malformed Authorization header.")
    payload = decode_token(token, _secret())
    username = payload.get("sub")
    role = payload.get("role") or "Viewer"
    g.api_user = {"username": username, "role": role}
    return g.api_user


def require_auth(view):
    """Require a valid Bearer JWT on the route."""

    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        try:
            _authenticate_request()
        except AuthError as exc:
            return jsonify({"success": False, "error": exc.code,
                            "message": exc.message}), exc.status
        return view(*args, **kwargs)

    return wrapped


def require_roles(*roles):
    """Require a valid JWT *and* one of the given roles (case-insensitive).

    Wrong role -> 403. ``Viewer`` is read-only by construction: no write
    route is decorated with Viewer, and write routes check roles first.
    """
    allowed = {r.lower() for r in roles}

    def decorator(view):
        @functools.wraps(view)
        def wrapped(*args, **kwargs):
            try:
                user = _authenticate_request()
            except AuthError as exc:
                return jsonify({"success": False, "error": exc.code,
                                "message": exc.message}), exc.status
            if (user.get("role") or "").lower() not in allowed:
                return jsonify({
                    "success": False, "error": "forbidden",
                    "message": "This role may not perform this action."}), 403
            return view(*args, **kwargs)

        return wrapped

    return decorator
