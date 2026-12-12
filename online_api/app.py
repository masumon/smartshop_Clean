"""SmartShop POS — secure online API (Step 7).

Flask app factory over the SEPARATE online database only. Local use and
tests only — no deployment, no fake data, no ABO database access.

Security:
  * POST /api/v1/auth/login issues a JWT (HS256, 1h, sub/role) checked
    against ``api_users`` bcrypt hashes. Every other /api/v1/* route
    requires a Bearer token; bad/expired tokens are 401.
  * Roles (the online schema stores owner/admin/manager/viewer only):
    owner/admin/manager have full read (profit fields included) and
    manager is the selling role that may create sales; viewer is
    GET-only and never sees profit fields. ``/users`` is owner/admin/
    manager only. Wrong role is 403. ("Cashier"/"Service" are accepted
    as token-role aliases for forward compatibility, but the current
    schema cannot mint them.)
  * In-memory per-IP+token rate limiter (default 120 req/min) -> 429
    with a Retry-After header. Resettable via ``reset_rate_limits(app)``
    and configurable via ``create_app(rate_limit_per_minute=...)``.
  * Consistent JSON errors ``{success:false, error, message}``; unknown
    routes are JSON 404s; no stack traces; DEBUG is off.

Money: server-side only. Client-supplied prices/totals are ignored;
unit prices come from the products table and totals are computed here.
POST /sales is one atomic transaction (sale + items + stock +
movements + payment + customer totals) and honours Idempotency-Key:
same key + same payload returns the original response; same key +
different payload is 409.

Empty tables return empty lists — never invented numbers. The dashboard
reads the precomputed ``dashboard_summary`` row for today and only
computes (from real rows) and stores it when no row exists yet.
"""

import json
import math
import os
import random
import secrets
import string
import time
from collections import deque
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import Flask, g, jsonify, request

from . import ensure_api_tables, get_conn, init_online_db, payload_hash
from .auth import get_current_user, login_user, require_auth, require_roles

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PAYMENT_METHODS = (
    "cash", "card", "mobile_banking", "bank_transfer", "cheque", "due",
)
PROFIT_KEYS = ("profit", "total_profit", "gross_profit", "net_profit")
# Roles the online schema can actually store (api_users CHECK):
# owner / admin / manager / viewer (lowercase). "Cashier" and "Service"
# are kept as aliases below: the current schema cannot mint them, but a
# token carrying one is treated like the matching staff role — manager
# is the selling role (creates sales, full read), viewer is read-only.
READ_ROLES = ("owner", "admin", "manager", "viewer")
ADMIN_MANAGER = ("owner", "admin", "manager")
# Roles allowed to read each resource (GET). Writes are separate.
PRODUCT_READERS = ("owner", "admin", "manager", "cashier", "service",
                   "viewer")
SALE_READERS = ("owner", "admin", "manager", "cashier", "viewer")
CUSTOMER_READERS = ("owner", "admin", "manager", "cashier", "service",
                    "viewer")
SERVICE_READERS = ("owner", "admin", "manager", "service", "viewer")
SALE_CREATORS = ("owner", "admin", "manager", "cashier")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _money(value):
    """Decimal -> float rounded to 2dp (BDT); bad input -> 0.0."""
    try:
        return float(Decimal(str(value)).quantize(Decimal("0.01")))
    except (InvalidOperation, ValueError, TypeError):
        return 0.0


def _dec(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0")


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _today():
    return date.today().isoformat()


def _row_dict(row):
    return dict(row) if row is not None else None


def _table_exists(conn, table):
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,)).fetchone()
    return row is not None


def _columns(conn, table):
    return {r[1] for r in conn.execute(
        "PRAGMA table_info(%s)" % table).fetchall()}


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _err(status, code, message):
    return jsonify({"success": False, "error": code,
                    "message": message}), status


def _ok(data=None, status=200, **extra):
    body = {"success": True}
    body.update(extra)
    if data is not None:
        body["data"] = data
    return jsonify(body), status


def _strip_profit(data, role):
    """Profit/cost fields are owner/admin/manager-only; hide from others."""
    if (role or "").lower() in ("owner", "admin", "manager"):
        return data
    if isinstance(data, dict):
        return {k: v for k, v in data.items() if k not in PROFIT_KEYS
                and k != "purchase_price"}
    return data


def _strip_cost(row, role):
    if (role or "").lower() in ("owner", "admin", "manager"):
        return row
    row = dict(row)
    row.pop("purchase_price", None)
    return row


def _parse_pagination():
    """Return (page, per_page) or a (response, status) error tuple."""
    raw_page = request.args.get("page", "1")
    raw_per = request.args.get("per_page", "20")
    try:
        page = int(raw_page)
        per_page = int(raw_per)
    except (TypeError, ValueError):
        return _err(400, "invalid_pagination",
                    "page and per_page must be integers.")
    if page < 1 or per_page < 1:
        return _err(400, "invalid_pagination",
                    "page and per_page must be at least 1.")
    per_page = min(per_page, 100)
    return page, per_page


def _paginate(items, total, page, per_page):
    pages = max(1, math.ceil(total / per_page)) if total else 1
    page_body = {"items": items, "page": page, "per_page": per_page,
                 "total": total, "pages": pages}
    body = {"success": True}
    body.update(page_body)
    body["data"] = page_body
    return jsonify(body), 200


def _list_query(conn, base_select, count_select, params, page, per_page):
    total = conn.execute(count_select, params).fetchone()[0]
    rows = conn.execute(
        "%s LIMIT ? OFFSET ?" % base_select,
        params + [per_page, (page - 1) * per_page]).fetchall()
    return [_row_dict(r) for r in rows], total


# ---------------------------------------------------------------------------
# Rate limiting (in-memory, per IP + token, testable / resettable)
# ---------------------------------------------------------------------------

def _rate_limit_store(app):
    store = app.config.get("RATE_LIMIT_STORE")
    if store is None:
        store = {}
        app.config["RATE_LIMIT_STORE"] = store
    return store


def reset_rate_limits(app):
    """Clear all rate-limit counters (used by tests)."""
    _rate_limit_store(app).clear()


# ---------------------------------------------------------------------------
# Dashboard summary (precomputed table; compute + store only if missing)
# ---------------------------------------------------------------------------

def _compute_dashboard(conn, today):
    """Compute today's summary purely from real rows. No fake numbers."""
    sales = conn.execute(
        "SELECT COALESCE(SUM(total_amount), 0) AS total,"
        " COUNT(*) AS n FROM sales WHERE substr(created_at, 1, 10) = ?"
        " AND status = 'completed'",
        (today,)).fetchone()
    total_sales = _money(sales["total"])
    sales_count = int(sales["n"])
    profit = Decimal("0")
    if _table_exists(conn, "sale_items") and _table_exists(conn, "products"):
        try:
            cogs = conn.execute(
                "SELECT COALESCE(SUM(si.quantity * p.purchase_price"
                " + si.discount), 0)"
                " AS cogs FROM sale_items si"
                " JOIN sales s ON s.id = si.sale_id"
                " JOIN products p ON p.id = si.product_id"
                " WHERE substr(s.created_at, 1, 10) = ?"
                " AND s.status = 'completed'",
                (today,)).fetchone()
            profit = _dec(total_sales) - _dec(cogs["cogs"])
        except Exception:
            profit = Decimal("0")
    due_total = Decimal("0")
    try:
        due_row = conn.execute(
            "SELECT COALESCE(SUM(due_amount), 0) AS due FROM sales"
            " WHERE due_amount > 0 AND status = 'completed'").fetchone()
        due_total = _dec(due_row["due"])
    except Exception:
        pass
    total_customers = 0
    if _table_exists(conn, "customers"):
        total_customers = int(conn.execute(
            "SELECT COUNT(*) FROM customers").fetchone()[0])
    low_stock = 0
    if _table_exists(conn, "products"):
        try:
            low_stock = int(conn.execute(
                "SELECT COUNT(*) FROM products WHERE is_active = 1"
                " AND stock_quantity <= COALESCE(low_stock_alert, 10)"
                ).fetchone()[0])
        except Exception:
            low_stock = 0
    return {
        "date": today,
        "total_sales": total_sales,
        "sales_count": sales_count,
        "total_orders": sales_count,
        "total_profit": _money(profit),
        "gross_profit": _money(profit),
        "net_profit": _money(profit),
        "due_total": _money(due_total),
        "total_customers": total_customers,
        "low_stock_count": low_stock,
    }


def _store_dashboard(conn, summary):
    """Upsert today's row, writing only columns the table actually has."""
    if not _table_exists(conn, "dashboard_summary"):
        return
    cols = _columns(conn, "dashboard_summary")
    values = {k: v for k, v in summary.items() if k in cols}
    if "date" not in values:
        return
    if "updated_at" in cols:
        values["updated_at"] = _now()
    if "created_at" in cols and "created_at" not in values:
        values["created_at"] = _now()
    names = list(values)
    placeholders = ", ".join("?" for _ in names)
    assignments = ", ".join("%s = excluded.%s" % (n, n) for n in names
                            if n != "date")
    try:
        conn.execute(
            "INSERT INTO dashboard_summary (%s) VALUES (%s)"
            " ON CONFLICT(date) DO UPDATE SET %s"
            % (", ".join(names), placeholders, assignments),
            [values[n] for n in names])
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        try:
            existing = conn.execute(
                "SELECT 1 FROM dashboard_summary WHERE date = ?",
                (summary["date"],)).fetchone()
            if existing:
                sets = ", ".join("%s = ?" % n for n in names if n != "date")
                conn.execute(
                    "UPDATE dashboard_summary SET %s WHERE date = ?" % sets,
                    [values[n] for n in names if n != "date"]
                    + [summary["date"]])
            else:
                conn.execute(
                    "INSERT INTO dashboard_summary (%s) VALUES (%s)"
                    % (", ".join(names), placeholders),
                    [values[n] for n in names])
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass


def _read_dashboard(conn):
    """Precomputed row for today; compute + store only when absent.

    Uses online_db.get/recompute_dashboard_summary when that module is
    present (the canonical precomputed-table helpers); otherwise falls
    back to the local compute/store pair above.
    """
    today = _today()
    try:
        from .online_db import (get_dashboard_summary,
                                recompute_dashboard_summary)
    except Exception:
        get_dashboard_summary = recompute_dashboard_summary = None
    if get_dashboard_summary is not None:
        try:
            stored = get_dashboard_summary(conn, today)
        except Exception:
            stored = None
        if stored is None:
            stored = recompute_dashboard_summary(conn, today)
        out = {
            "date": today,
            "total_sales": _money(stored.get("total_sales", 0)),
            "sales_count": int(stored.get("total_orders", 0)),
            "total_orders": int(stored.get("total_orders", 0)),
            "total_profit": _money(stored.get("total_profit", 0)),
            "gross_profit": _money(stored.get("total_profit", 0)),
            "due_total": _money(stored.get("due_total", 0)),
            "low_stock_count": int(stored.get("low_stock_count", 0)),
        }
        if stored.get("computed_at"):
            out["computed_at"] = str(stored["computed_at"])
        return out
    if not _table_exists(conn, "dashboard_summary"):
        return _compute_dashboard(conn, today)
    row = conn.execute(
        "SELECT * FROM dashboard_summary WHERE date = ?",
        (today,)).fetchone()
    computed = _compute_dashboard(conn, today)
    if row is None:
        _store_dashboard(conn, computed)
        return computed
    stored = _row_dict(row)
    merged = dict(computed)
    for key, value in stored.items():
        if value is not None:
            merged[key] = value
    # Keep stored money as floats.
    for key in ("total_sales", "total_profit", "gross_profit",
                "net_profit", "due_total"):
        if key in merged:
            merged[key] = _money(merged[key])
    for key in ("sales_count", "total_orders", "total_customers",
                "low_stock_count"):
        if key in merged:
            try:
                merged[key] = int(merged[key])
            except (TypeError, ValueError):
                pass
    return merged


# ---------------------------------------------------------------------------
# Row normalisers (column-alias tolerant; never invent missing values)
# ---------------------------------------------------------------------------

def _product_out(row, role):
    p = _row_dict(row)
    out = {
        "id": p.get("id"),
        "barcode": p.get("barcode"),
        "name": p.get("name"),
        "category": p.get("category"),
        "brand": p.get("brand"),
        "unit": p.get("unit", "pcs"),
        "sale_price": _money(p.get("sale_price", p.get("price", 0))),
        "purchase_price": _money(p.get("purchase_price", 0)),
        "stock_quantity": int(p.get("stock_quantity",
                                    p.get("stock", p.get("quantity", 0)))
                              or 0),
        "low_stock_alert": int(p.get("low_stock_alert", 10) or 0),
        "description": p.get("description"),
        "is_active": p.get("is_active", 1),
        "created_at": p.get("created_at"),
    }
    out["low_stock"] = out["stock_quantity"] <= out["low_stock_alert"]
    return _strip_cost(out, role)


def _sale_out(row, role):
    s = _row_dict(row)
    out = {
        "id": s.get("id"),
        "invoice_no": s.get("invoice_no"),
        "customer_id": s.get("customer_id"),
        "customer_name": s.get("customer_name"),
        "user_id": s.get("user_id"),
        "total_amount": _money(s.get("total_amount", 0)),
        "discount": _money(s.get("discount", 0)),
        "tax": _money(s.get("tax", 0)),
        "paid_amount": _money(s.get("paid_amount", 0)),
        "due_amount": _money(s.get("due_amount", 0)),
        "payment_method": s.get("payment_method"),
        "status": s.get("status"),
        "notes": s.get("notes"),
        "created_at": s.get("created_at"),
    }
    return _strip_profit(out, role)


def _customer_out(row, due=0.0, sales_count=0, total_spent=0.0):
    c = _row_dict(row)
    return {
        "id": c.get("id"),
        "name": c.get("name"),
        "phone": c.get("phone"),
        "email": c.get("email"),
        "address": c.get("address"),
        "loyalty_points": int(c.get("loyalty_points", 0) or 0),
        "total_purchase": _money(c.get("total_purchase", 0)),
        "is_active": c.get("is_active", 1),
        "created_at": c.get("created_at"),
        "due_amount": _money(due),
        "sales_count": int(sales_count),
        "total_spent": _money(total_spent),
    }


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------

def create_app(online_db_path, jwt_secret=None, rate_limit_per_minute=120,
               rate_limit_window_seconds=60, **kwargs):
    """Build the online API Flask app.

    ``online_db_path`` is the separate online SQLite file. ``jwt_secret``
    defaults to the ONLINE_API_JWT_SECRET env var, else a fresh random
    secret for this process (tokens then do not survive a restart).
    ``rate_limit_per_minute`` is overridable for tests (small values
    make the 429 behaviour check fast). Also accepts ``rate_limit=``
    as an alias kwarg.
    """
    if "rate_limit" in kwargs:
        rate_limit_per_minute = kwargs["rate_limit"]
    secret = jwt_secret or os.environ.get("ONLINE_API_JWT_SECRET")
    if not secret:
        secret = secrets.token_hex(32)

    app = Flask(__name__)
    app.config.update(
        ONLINE_DB_PATH=online_db_path,
        ONLINE_API_JWT_SECRET=secret,
        RATE_LIMIT_PER_MINUTE=int(rate_limit_per_minute),
        RATE_LIMIT_WINDOW_SECONDS=int(rate_limit_window_seconds),
        RATE_LIMIT_STORE={},
        DEBUG=False,
        TESTING=False,
    )
    app.json.sort_keys = False

    init_online_db(online_db_path)
    ensure_api_tables(db_path=online_db_path)

    # -- rate limiting: every /api/v1/* request, per IP + token ---------
    @app.before_request
    def _rate_limit():
        if not request.path.startswith("/api/v1/"):
            return None
        limit = app.config["RATE_LIMIT_PER_MINUTE"]
        window = app.config["RATE_LIMIT_WINDOW_SECONDS"]
        identity = request.headers.get("Authorization") or "anon"
        key = "%s|%s" % (request.remote_addr or "unknown", identity)
        now = time.monotonic()
        store = _rate_limit_store(app)
        bucket = store.setdefault(key, deque())
        while bucket and bucket[0] <= now - window:
            bucket.popleft()
        if len(bucket) >= limit:
            retry_after = max(
                1, math.ceil(window - (now - bucket[0])))
            resp = jsonify({
                "success": False, "error": "rate_limited",
                "message": "Too many requests; please slow down."})
            resp.status_code = 429
            resp.headers["Retry-After"] = str(retry_after)
            return resp
        bucket.append(now)
        return None

    # -- JSON error handlers (never HTML, never a stack trace) -----------
    @app.errorhandler(404)
    def _not_found(exc):
        return _err(404, "not_found",
                    "The requested resource was not found.")

    @app.errorhandler(405)
    def _not_allowed(exc):
        return _err(405, "method_not_allowed",
                    "This method is not allowed on this resource.")

    @app.errorhandler(400)
    def _bad_request(exc):
        return _err(400, "bad_request", "The request was not valid.")

    @app.errorhandler(Exception)
    def _server_error(exc):
        app.logger.exception("Unhandled online API error")
        return _err(500, "internal_error",
                    "An internal error occurred. Please try again.")

    def _conn():
        return get_conn(app.config["ONLINE_DB_PATH"])

    def _role():
        user = get_current_user()
        return (user or {}).get("role") or "Viewer"

    # -- auth -------------------------------------------------------------
    @app.route("/api/v1/auth/login", methods=["POST"])
    def login():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return _err(400, "invalid_body",
                        "Request body must be a JSON object.")
        username = body.get("username")
        password = body.get("password")
        if not username or not password:
            return _err(400, "missing_fields",
                        "username and password are required.")
        result = login_user(app.config["ONLINE_DB_PATH"],
                            username, password,
                            app.config["ONLINE_API_JWT_SECRET"])
        if result is None:
            return _err(401, "invalid_credentials",
                        "Invalid username or password.")
        return _ok({"token": result["token"], "user": result["user"]},
                   token=result["token"], user=result["user"])

    # -- health -----------------------------------------------------------
    @app.route("/api/v1/health", methods=["GET"])
    @require_auth
    def health():
        return _ok({"status": "ok", "service": "smartshop-online-api"})

    # -- dashboard --------------------------------------------------------
    @app.route("/api/v1/dashboard/summary", methods=["GET"])
    @require_roles(*READ_ROLES)
    def dashboard_summary():
        conn = _conn()
        try:
            summary = _read_dashboard(conn)
        finally:
            conn.close()
        return _ok(_strip_profit(summary, _role()))

    # -- products ---------------------------------------------------------
    @app.route("/api/v1/products", methods=["GET"])
    @require_roles(*PRODUCT_READERS)
    def list_products():
        parsed = _parse_pagination()
        if not isinstance(parsed[0], int):
            return parsed
        page, per_page = parsed
        where, params = ["1=1"], []
        search = request.args.get("search") or request.args.get("q")
        if search:
            where.append("(name LIKE ? OR barcode LIKE ?)")
            params += ["%%%s%%" % search, "%%%s%%" % search]
        category = request.args.get("category")
        if category:
            where.append("category = ?")
            params.append(category)
        if (request.args.get("low_stock") or "").lower() in ("1", "true"):
            where.append("stock_quantity <= COALESCE(low_stock_alert, 10)")
        clause = " WHERE " + " AND ".join(where)
        conn = _conn()
        try:
            items, total = _list_query(
                conn,
                "SELECT * FROM products%s ORDER BY id ASC" % clause,
                "SELECT COUNT(*) FROM products%s" % clause,
                list(params), page, per_page)
        finally:
            conn.close()
        role = _role()
        return _paginate([_product_out(r, role) for r in items],
                         total, page, per_page)

    @app.route("/api/v1/products/<int:product_id>", methods=["GET"])
    @require_roles(*PRODUCT_READERS)
    def get_product(product_id):
        conn = _conn()
        try:
            row = conn.execute("SELECT * FROM products WHERE id = ?",
                               (product_id,)).fetchone()
        finally:
            conn.close()
        if row is None:
            return _err(404, "not_found", "Product not found.")
        return _ok(_product_out(row, _role()))

    # -- stock ------------------------------------------------------------
    @app.route("/api/v1/stock", methods=["GET"])
    @require_roles(*PRODUCT_READERS)
    def list_stock():
        parsed = _parse_pagination()
        if not isinstance(parsed[0], int):
            return parsed
        page, per_page = parsed
        conn = _conn()
        try:
            items, total = _list_query(
                conn,
                "SELECT * FROM products ORDER BY id ASC",
                "SELECT COUNT(*) FROM products", [], page, per_page)
        finally:
            conn.close()
        role = _role()
        return _paginate([_product_out(r, role) for r in items],
                         total, page, per_page)

    # -- sales ------------------------------------------------------------
    @app.route("/api/v1/sales", methods=["GET"])
    @require_roles(*SALE_READERS)
    def list_sales():
        parsed = _parse_pagination()
        if not isinstance(parsed[0], int):
            return parsed
        page, per_page = parsed
        where, params = ["1=1"], []
        if request.args.get("customer_id"):
            try:
                where.append("s.customer_id = ?")
                params.append(int(request.args["customer_id"]))
            except ValueError:
                return _err(400, "invalid_filter",
                            "customer_id must be an integer.")
        if request.args.get("status"):
            where.append("s.status = ?")
            params.append(request.args["status"])
        if request.args.get("date"):
            where.append("substr(s.created_at, 1, 10) = ?")
            params.append(request.args["date"])
        clause = " WHERE " + " AND ".join(where)
        conn = _conn()
        try:
            items, total = _list_query(
                conn,
                "SELECT s.*, c.name AS customer_name FROM sales s"
                " LEFT JOIN customers c ON c.id = s.customer_id"
                "%s ORDER BY s.id ASC" % clause,
                "SELECT COUNT(*) FROM sales s%s" % clause,
                list(params), page, per_page)
        finally:
            conn.close()
        role = _role()
        return _paginate([_sale_out(r, role) for r in items],
                         total, page, per_page)

    @app.route("/api/v1/sales/<int:sale_id>", methods=["GET"])
    @require_roles(*SALE_READERS)
    def get_sale(sale_id):
        conn = _conn()
        try:
            row = conn.execute(
                "SELECT s.*, c.name AS customer_name FROM sales s"
                " LEFT JOIN customers c ON c.id = s.customer_id"
                " WHERE s.id = ?", (sale_id,)).fetchone()
            if row is None:
                return _err(404, "not_found", "Sale not found.")
            items = conn.execute(
                "SELECT si.*, p.name AS product_name FROM sale_items si"
                " JOIN products p ON p.id = si.product_id"
                " WHERE si.sale_id = ? ORDER BY si.id ASC",
                (sale_id,)).fetchall()
            payments = []
            if _table_exists(conn, "payments"):
                payments = [_row_dict(r) for r in conn.execute(
                    "SELECT * FROM payments WHERE sale_id = ?"
                    " ORDER BY id ASC", (sale_id,)).fetchall()]
                for p in payments:
                    p["amount"] = _money(p.get("amount", 0))
            elif _table_exists(conn, "payment_transactions"):
                payments = [_row_dict(r) for r in conn.execute(
                    "SELECT * FROM payment_transactions WHERE sale_id = ?"
                    " ORDER BY id ASC", (sale_id,)).fetchall()]
                for p in payments:
                    p["amount"] = _money(p.get("amount", 0))
        finally:
            conn.close()
        out = _sale_out(row, _role())
        out["items"] = [{
            "id": i.get("id"), "product_id": i.get("product_id"),
            "product_name": i.get("product_name"),
            "quantity": i.get("quantity"),
            "unit_price": _money(i.get("unit_price", 0)),
            "total_price": _money(i.get("total_price", 0)),
            "discount": _money(i.get("discount", 0)),
        } for i in (_row_dict(r) for r in items)]
        out["payments"] = payments
        return _ok(out)

    @app.route("/api/v1/sales", methods=["POST"])
    @require_roles(*SALE_CREATORS)
    def create_sale():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return _err(400, "invalid_body",
                        "Request body must be a JSON object.")
        user = get_current_user() or {}
        username = user.get("username") or "unknown"
        idem_key = (request.headers.get("Idempotency-Key") or "").strip()
        conn = _conn()
        try:
            ensure_api_tables(conn=conn)
            # -- idempotency: same key + same payload -> original reply;
            #    same key + different payload -> 409.
            if idem_key:
                existing = conn.execute(
                    "SELECT payload_hash, response_status, response_body"
                    " FROM idempotency_keys WHERE username = ?"
                    " AND idempotency_key = ?",
                    (username, idem_key)).fetchone()
                if existing is not None:
                    if existing["payload_hash"] != payload_hash(body):
                        return _err(
                            409, "idempotency_conflict",
                            "Idempotency-Key was already used with a"
                            " different payload.")
                    resp = jsonify(json.loads(existing["response_body"]))
                    resp.status_code = int(existing["response_status"])
                    return resp

            # -- validation (client prices/totals are ignored) ----------
            items_in = body.get("items")
            if not isinstance(items_in, list) or not items_in:
                return _err(400, "invalid_items",
                            "items must be a non-empty list.")
            customer_id = body.get("customer_id")
            if customer_id is not None:
                if not _is_int(customer_id):
                    return _err(400, "invalid_customer",
                                "customer_id must be an integer.")
                exists = conn.execute(
                    "SELECT 1 FROM customers WHERE id = ?",
                    (customer_id,)).fetchone()
                if exists is None:
                    return _err(400, "invalid_customer",
                                "Customer not found.")
            payment_method = body.get("payment_method") or "cash"
            if payment_method not in PAYMENT_METHODS:
                return _err(400, "invalid_payment_method",
                            "payment_method is not supported.")
            try:
                discount = _dec(body.get("discount", 0))
                tax = _dec(body.get("tax", 0))
                paid = _dec(body.get("paid_amount", 0))
            except Exception:
                return _err(400, "invalid_amount",
                            "discount, tax and paid_amount must be numbers.")
            if discount < 0 or tax < 0 or paid < 0:
                return _err(400, "invalid_amount",
                            "discount, tax and paid_amount must be >= 0.")
            notes = body.get("notes")

            # Resolve every line from the DB (price + stock from here).
            lines = []
            subtotal = Decimal("0")
            for entry in items_in:
                if not isinstance(entry, dict):
                    return _err(400, "invalid_items",
                                "Each item must be an object.")
                pid = entry.get("product_id")
                qty = entry.get("quantity")
                if not _is_int(pid) or not _is_int(qty) or qty <= 0:
                    return _err(400, "invalid_items",
                                "Each item needs product_id and a"
                                " quantity greater than 0.")
                prod = conn.execute(
                    "SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
                if prod is None:
                    return _err(400, "invalid_items",
                                "Product %s was not found." % pid)
                prod = _row_dict(prod)
                if prod.get("is_active") == 0:
                    return _err(400, "invalid_items",
                                "Product %s is not active." % pid)
                unit_price = _dec(prod.get("sale_price",
                                           prod.get("price", 0)))
                line_discount = _dec(entry.get("discount", 0))
                line_gross = unit_price * qty
                if line_discount < 0 or line_discount > line_gross:
                    return _err(400, "invalid_items",
                                "Item discount is not valid.")
                line_total = line_gross - line_discount
                stock = int(prod.get("stock_quantity",
                                     prod.get("stock",
                                            prod.get("quantity", 0))) or 0)
                if stock < qty:
                    return _err(400, "insufficient_stock",
                                "Not enough stock for product %s"
                                " (have %s, need %s)."
                                % (pid, stock, qty))
                lines.append({"product": prod, "quantity": qty,
                              "unit_price": unit_price,
                              "discount": line_discount,
                              "line_total": line_total,
                              "stock_before": stock})
                subtotal += line_total
            total = subtotal - discount + tax
            if total < 0:
                return _err(400, "invalid_amount",
                            "Sale total cannot be negative.")
            if paid > total:
                return _err(400, "invalid_amount",
                            "paid_amount cannot exceed the sale total.")
            due = total - paid

            # -- atomic write -------------------------------------------
            conn.isolation_level = None
            try:
                conn.execute("BEGIN IMMEDIATE")
                sale_id = None
                invoice_no = None
                sale_cols = _columns(conn, "sales")
                sale_vals = {
                    "invoice_no": None,  # set per attempt below
                    "customer_id": customer_id,
                    "total_amount": _money(total),
                    "discount": _money(discount),
                    "tax": _money(tax),
                    "paid_amount": _money(paid),
                    "due_amount": _money(due),
                    "payment_method": payment_method,
                    "status": "completed",
                    "notes": notes,
                    "created_at": _now(),
                }
                if "user_id" in sale_cols:
                    sale_vals["user_id"] = None
                if "idempotency_key" in sale_cols and idem_key:
                    sale_vals["idempotency_key"] = (
                        "api:%s:%s" % (username, idem_key))
                sale_names = [k for k in sale_vals if k in sale_cols]
                for _attempt in range(5):
                    invoice_no = "INV-%s-%s" % (
                        datetime.now().strftime("%Y%m%d"),
                        "".join(random.choices(string.digits, k=6)))
                    sale_vals["invoice_no"] = invoice_no
                    try:
                        cur = conn.execute(
                            "INSERT INTO sales (%s) VALUES (%s)"
                            % (", ".join(sale_names),
                               ", ".join("?" for _ in sale_names)),
                            [sale_vals[n] for n in sale_names])
                        sale_id = cur.lastrowid
                        break
                    except Exception as exc:
                        if "UNIQUE" in str(exc) and "invoice_no" in str(exc):
                            continue
                        raise
                if sale_id is None:
                    raise RuntimeError("could not create a unique invoice")
                for line in lines:
                    prod = line["product"]
                    cur = conn.execute(
                        "UPDATE products SET stock_quantity ="
                        " stock_quantity - ? WHERE id = ?"
                        " AND stock_quantity >= ?",
                        (line["quantity"], prod["id"], line["quantity"]))
                    if cur.rowcount != 1:
                        raise ValueError("insufficient_stock")
                    conn.execute(
                        "INSERT INTO sale_items (sale_id, product_id,"
                        " quantity, unit_price, total_price, discount)"
                        " VALUES (?, ?, ?, ?, ?, ?)",
                        (sale_id, prod["id"], line["quantity"],
                         _money(line["unit_price"]),
                         _money(line["line_total"]),
                         _money(line["discount"])))
                    if _table_exists(conn, "stock_movements"):
                        cols = _columns(conn, "stock_movements")
                        mov = {"product_id": prod["id"],
                               "movement_type": "sale",
                               "quantity": -line["quantity"],
                               "stock_before": line["stock_before"],
                               "stock_after": line["stock_before"]
                               - line["quantity"],
                               "reference": invoice_no,
                               "reason": "sale",
                               "created_at": _now()}
                        names = [k for k in mov if k in cols]
                        conn.execute(
                            "INSERT INTO stock_movements (%s) VALUES (%s)"
                            % (", ".join(names),
                               ", ".join("?" for _ in names)),
                            [mov[n] for n in names])
                if paid > 0 and _table_exists(conn, "payments"):
                    cols = _columns(conn, "payments")
                    pay = {"sale_id": sale_id, "customer_id": customer_id,
                           "amount": _money(paid),
                           "payment_method": payment_method,
                           "status": "completed",
                           "transaction_id": invoice_no,
                           "created_at": _now()}
                    if "idempotency_key" in cols and idem_key:
                        pay["idempotency_key"] = (
                            "api:%s:%s:pay" % (username, idem_key))
                    names = [k for k in pay if k in cols]
                    conn.execute(
                        "INSERT INTO payments (%s) VALUES (%s)"
                        % (", ".join(names),
                           ", ".join("?" for _ in names)),
                        [pay[n] for n in names])
                if customer_id is not None:
                    cols = _columns(conn, "customers")
                    if "total_purchase" in cols:
                        conn.execute(
                            "UPDATE customers SET total_purchase ="
                            " COALESCE(total_purchase, 0) + ? WHERE id = ?",
                            (_money(total), customer_id))
                sale_row = conn.execute(
                    "SELECT s.*, c.name AS customer_name FROM sales s"
                    " LEFT JOIN customers c ON c.id = s.customer_id"
                    " WHERE s.id = ?", (sale_id,)).fetchone()
                out = _sale_out(sale_row, _role())
                out["items"] = [{
                    "product_id": ln["product"]["id"],
                    "product_name": ln["product"].get("name"),
                    "quantity": ln["quantity"],
                    "unit_price": _money(ln["unit_price"]),
                    "total_price": _money(ln["line_total"]),
                    "discount": _money(ln["discount"]),
                } for ln in lines]
                body_out = {"success": True, "data": out}
                if idem_key:
                    conn.execute(
                        "INSERT INTO idempotency_keys (username,"
                        " idempotency_key, payload_hash, response_status,"
                        " response_body, sale_id, created_at)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (username, idem_key, payload_hash(body), 201,
                         json.dumps(body_out), sale_id, _now()))
                conn.execute("COMMIT")
            except ValueError as exc:
                try:
                    conn.execute("ROLLBACK")
                except Exception:
                    pass
                if str(exc) == "insufficient_stock":
                    return _err(400, "insufficient_stock",
                                "Not enough stock for one of the products.")
                raise
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except Exception:
                    pass
                raise
            return jsonify(body_out), 201
        finally:
            conn.close()

    # -- customers --------------------------------------------------------
    @app.route("/api/v1/customers", methods=["GET"])
    @require_roles(*CUSTOMER_READERS)
    def list_customers():
        parsed = _parse_pagination()
        if not isinstance(parsed[0], int):
            return parsed
        page, per_page = parsed
        where, params = ["1=1"], []
        search = request.args.get("search") or request.args.get("q")
        if search:
            where.append("(name LIKE ? OR phone LIKE ?)")
            params += ["%%%s%%" % search, "%%%s%%" % search]
        clause = " WHERE " + " AND ".join(where)
        conn = _conn()
        try:
            items, total = _list_query(
                conn,
                "SELECT * FROM customers%s ORDER BY id ASC" % clause,
                "SELECT COUNT(*) FROM customers%s" % clause,
                list(params), page, per_page)
            out = []
            for row in items:
                agg = conn.execute(
                    "SELECT COALESCE(SUM(due_amount), 0) AS due,"
                    " COALESCE(SUM(total_amount), 0) AS spent,"
                    " COUNT(*) AS n FROM sales WHERE customer_id = ?",
                    (row["id"],)).fetchone()
                out.append(_customer_out(row, due=agg["due"],
                                        sales_count=agg["n"],
                                        total_spent=agg["spent"]))
        finally:
            conn.close()
        return _paginate(out, total, page, per_page)

    @app.route("/api/v1/customers/<int:customer_id>", methods=["GET"])
    @require_roles(*CUSTOMER_READERS)
    def get_customer(customer_id):
        conn = _conn()
        try:
            row = conn.execute("SELECT * FROM customers WHERE id = ?",
                               (customer_id,)).fetchone()
            if row is None:
                return _err(404, "not_found", "Customer not found.")
            agg = conn.execute(
                "SELECT COALESCE(SUM(due_amount), 0) AS due,"
                " COALESCE(SUM(total_amount), 0) AS spent,"
                " COUNT(*) AS n FROM sales WHERE customer_id = ?",
                (customer_id,)).fetchone()
        finally:
            conn.close()
        return _ok(_customer_out(row, due=agg["due"],
                                 sales_count=agg["n"],
                                 total_spent=agg["spent"]))

    # -- users (Admin/Manager only; never returns password hashes) ------
    @app.route("/api/v1/users", methods=["GET"])
    @require_roles(*ADMIN_MANAGER)
    def list_users():
        parsed = _parse_pagination()
        if not isinstance(parsed[0], int):
            return parsed
        page, per_page = parsed
        conn = _conn()
        try:
            cols = _columns(conn, "api_users")
            select = "id, username, role"
            if "created_at" in cols:
                select += ", created_at"
            if "is_active" in cols:
                select += ", is_active"
            items, total = _list_query(
                conn,
                "SELECT %s FROM api_users ORDER BY id ASC" % select,
                "SELECT COUNT(*) FROM api_users", [], page, per_page)
        finally:
            conn.close()
        return _paginate(items, total, page, per_page)

    # -- services (honest 404 when the online DB has no service table) --
    @app.route("/api/v1/services", methods=["GET"])
    @require_roles(*SERVICE_READERS)
    def list_services():
        parsed = _parse_pagination()
        if not isinstance(parsed[0], int):
            return parsed
        page, per_page = parsed
        conn = _conn()
        try:
            if not _table_exists(conn, "services"):
                return _err(404, "not_found",
                            "Service records are not available in the"
                            " online database.")
            items, total = _list_query(
                conn,
                "SELECT * FROM services ORDER BY id ASC",
                "SELECT COUNT(*) FROM services", [], page, per_page)
        finally:
            conn.close()
        return _paginate(items, total, page, per_page)

    return app


__all__ = ["create_app", "reset_rate_limits"]
