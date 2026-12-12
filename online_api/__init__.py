"""SmartShop POS — secure online API package (Step 7).

The online API talks ONLY to the separate online database (a SQLite file
owned by this package) — never to the local POS database and never to ABO
Enterprise. Local use / tests only; no deployment, no fake data.

``online_api.online_db`` (built by worker A in parallel) owns the online
schema when it is present. This ``__init__`` delegates to it when it can
be imported and otherwise falls back to a minimal local implementation of
the same tables, so the API works standalone and keeps working once
``online_db.py`` lands. The fallback creates exactly the tables the Step 7
contract assumes:

    products, customers, sales, sale_items, stock_movements, payments,
    dashboard_summary,
    api_users(username UNIQUE, password_hash bcrypt, role),
    idempotency_keys (needed for POST /sales Idempotency-Key support).

Money is stored as REAL (NUMERIC(12,2) equivalent in SQLite). No secret
is ever printed or logged by this package.
"""

import hashlib
import sqlite3

__all__ = [
    "get_conn",
    "init_online_db",
    "create_api_user",
    "ensure_api_tables",
]

# ---------------------------------------------------------------------------
# Delegation to online_api.online_db when it exists (worker A, parallel).
# ---------------------------------------------------------------------------

_online_db = None
try:  # pragma: no cover - depends on parallel worker's file landing
    from . import online_db as _online_db  # noqa: F401
except Exception:  # missing, or still being written: fall back locally
    _online_db = None


def _online_fn(*names):
    """Return the first callable of the given names on online_db, or None."""
    if _online_db is None:
        return None
    for name in names:
        fn = getattr(_online_db, name, None)
        if callable(fn):
            return fn
    return None


# ---------------------------------------------------------------------------
# Fallback schema (used when online_db is absent, or to fill gaps in it).
# Column names mirror the local POS schema (db.py) so synced rows line up.
# ---------------------------------------------------------------------------

_FALLBACK_SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    barcode TEXT UNIQUE,
    name TEXT NOT NULL,
    category TEXT,
    brand TEXT,
    unit TEXT DEFAULT 'pcs',
    purchase_price REAL DEFAULT 0,
    sale_price REAL NOT NULL,
    stock_quantity INTEGER DEFAULT 0,
    low_stock_alert INTEGER DEFAULT 10,
    description TEXT,
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT UNIQUE,
    email TEXT,
    address TEXT,
    loyalty_points INTEGER DEFAULT 0,
    total_purchase REAL DEFAULT 0,
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_no TEXT UNIQUE NOT NULL,
    customer_id INTEGER,
    user_id INTEGER,
    total_amount REAL NOT NULL,
    discount REAL DEFAULT 0,
    tax REAL DEFAULT 0,
    paid_amount REAL DEFAULT 0,
    due_amount REAL DEFAULT 0,
    payment_method TEXT,
    status TEXT DEFAULT 'completed',
    notes TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES customers(id)
);
CREATE TABLE IF NOT EXISTS sale_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    unit_price REAL NOT NULL,
    total_price REAL NOT NULL,
    discount REAL DEFAULT 0,
    FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id)
);
CREATE TABLE IF NOT EXISTS stock_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    movement_type TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    stock_before INTEGER NOT NULL,
    stock_after INTEGER NOT NULL,
    unit_cost REAL,
    reason TEXT,
    reference TEXT,
    user_id INTEGER,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (product_id) REFERENCES products(id)
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_id INTEGER,
    customer_id INTEGER,
    amount REAL NOT NULL,
    payment_method TEXT,
    status TEXT DEFAULT 'success',
    transaction_id TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (sale_id) REFERENCES sales(id),
    FOREIGN KEY (customer_id) REFERENCES customers(id)
);
CREATE TABLE IF NOT EXISTS dashboard_summary (
    date TEXT PRIMARY KEY,
    total_sales REAL DEFAULT 0,
    sales_count INTEGER DEFAULT 0,
    total_profit REAL DEFAULT 0,
    gross_profit REAL DEFAULT 0,
    net_profit REAL DEFAULT 0,
    total_customers INTEGER DEFAULT 0,
    low_stock_count INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS api_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'Viewer',
    is_active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS idempotency_keys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    response_status INTEGER NOT NULL,
    response_body TEXT NOT NULL,
    sale_id INTEGER,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (username, idempotency_key)
);
"""


def get_conn(db_path):
    """Open a connection to the online DB (delegates to online_db if any).

    Row factory is ``sqlite3.Row`` so callers can use column names.
    """
    fn = _online_fn("get_conn", "get_connection", "connect")
    if fn is not None:
        try:
            conn = fn(db_path)
            conn.row_factory = sqlite3.Row
            return conn
        except TypeError:
            pass  # signature differs; fall through to the local helper
        except Exception:
            pass  # a half-written online_db must not break the API
    conn = sqlite3.connect(db_path, check_same_thread=False, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
    except sqlite3.Error:
        pass
    return conn


def ensure_api_tables(db_path=None, conn=None):
    """CREATE TABLE IF NOT EXISTS for every table the API relies on.

    Safe to run when online_db already created (some of) them: existing
    tables are left untouched, missing ones are created.
    """
    own_conn = None
    if conn is None:
        own_conn = sqlite3.connect(db_path, check_same_thread=False,
                                   timeout=10.0)
        own_conn.row_factory = sqlite3.Row
        conn = own_conn
    try:
        conn.executescript(_FALLBACK_SCHEMA)
        conn.commit()
    finally:
        if own_conn is not None:
            own_conn.close()


def init_online_db(db_path):
    """Initialise the online DB file (delegates to online_db when present).

    Always runs ``ensure_api_tables`` afterwards so the API-only tables
    (api_users, dashboard_summary, idempotency_keys, payments) exist even
    if online_db's own init does not create them yet.
    """
    fn = _online_fn("init_online_db", "init_db", "create_tables", "init")
    if fn is not None:
        try:
            try:
                result = fn(db_path)
            except TypeError:
                result = fn()
            # online_db.init_online_db returns an OPEN connection; close
            # it here so init never leaks a connection/lock behind.
            close = getattr(result, "close", None)
            if callable(close):
                close()
        except Exception:
            pass  # fall through: ensure tables locally below
    ensure_api_tables(db_path=db_path)
    return db_path


def create_api_user(db_path, username, password, role="Viewer"):
    """Create (or update) an API user with a bcrypt password hash.

    Delegates to online_db's helper when it provides one (worker A names
    it ``seed_api_user``); otherwise uses the local bcrypt implementation.
    Roles are stored lowercase: the online schema CHECKs
    role IN ('owner', 'admin', 'manager', 'viewer'), so 'Admin' is
    normalised to 'admin' before it is stored. Returns a dict without
    any hash. Never logs or returns the password or its hash.
    """
    role = (role or "viewer").lower()
    fn = _online_fn("seed_api_user", "create_api_user", "create_user",
                    "add_api_user")
    if fn is not None:
        try:
            result = fn(db_path, username, password, role)
            if isinstance(result, int):
                return {"id": result, "username": username, "role": role}
            if isinstance(result, dict):
                result = {k: v for k, v in result.items()
                          if "password" not in k and "hash" not in k}
                return result
        except TypeError:
            try:
                result = fn(username, password, role)
                if isinstance(result, int):
                    return {"id": result, "username": username,
                            "role": role}
                if isinstance(result, dict):
                    return {k: v for k, v in result.items()
                            if "password" not in k and "hash" not in k}
            except Exception:
                pass
        except Exception:
            pass
    import bcrypt

    password_hash = bcrypt.hashpw(password.encode("utf-8"),
                                  bcrypt.gensalt()).decode("utf-8")
    conn = get_conn(db_path)
    try:
        ensure_api_tables(conn=conn)
        conn.execute(
            """INSERT INTO api_users (username, password_hash, role)
               VALUES (?, ?, ?)
               ON CONFLICT(username) DO UPDATE SET
                   password_hash = excluded.password_hash,
                   role = excluded.role""",
            (username, password_hash, role),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id, username, role, created_at FROM api_users"
            " WHERE username = ?",
            (username,),
        ).fetchone()
        return dict(row) if row is not None else {
            "username": username, "role": role}
    finally:
        conn.close()


def payload_hash(payload):
    """Stable SHA-256 of a JSON-serialisable payload (idempotency)."""
    import json

    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                           default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
