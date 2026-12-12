"""Step 7 tests — secure online API (online_api/app.py + auth.py).

Flask test_client against a tempfile online DB seeded through the
online_api helpers (online_db when present, else the local fallback).
Covers: login success/fail, auth required, roles, pagination,
dashboard summary vs seeded rows, atomic sale creation + stock,
idempotency, and the rate limiter. No commit/push, no ABO, no secrets.
"""

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import jwt

from online_api import create_api_user, get_conn, init_online_db
from online_api.app import create_app, reset_rate_limits

JWT_SECRET = "step7-test-secret-do-not-use-in-production"
TODAY = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _insert(conn, table, values):
    """Insert *values* using only columns the table actually has."""
    cols = {r[1] for r in conn.execute(
        "PRAGMA table_info(%s)" % table).fetchall()}
    keep = {k: v for k, v in values.items() if k in cols}
    names = list(keep)
    conn.execute(
        "INSERT INTO %s (%s) VALUES (%s)"
        % (table, ", ".join(names), ", ".join("?" for _ in names)),
        [keep[n] for n in names])
    return conn.execute("SELECT last_insert_rowid()").fetchone()[0]


class Step7ApiTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "online_test.db")
        init_online_db(self.db_path)
        # Roles the online schema can store (api_users CHECK):
        # owner / admin / manager / viewer. Manager is the selling
        # role (creates sales, full read); viewer is read-only.
        for username, password, role in [
                ("owner", "OwnerPass123", "owner"),
                ("admin", "AdminPass123", "admin"),
                ("manager", "ManagerPass123", "manager"),
                ("viewer", "ViewerPass123", "viewer")]:
            create_api_user(self.db_path, username, password, role)
        conn = get_conn(self.db_path)
        try:
            # 25 regular products + 1 low-stock product.
            for i in range(1, 26):
                _insert(conn, "products", {
                    "name": "Product %02d" % i, "barcode": "BC%04d" % i,
                    "category": "General", "sale_price": 100 + i,
                    "purchase_price": 50 + i, "stock_quantity": 50,
                    "low_stock_alert": 5, "is_active": 1})
            _insert(conn, "products", {
                "name": "Low Stock Item", "barcode": "BCLOW1",
                "category": "General", "sale_price": 500,
                "purchase_price": 300, "stock_quantity": 2,
                "low_stock_alert": 5, "is_active": 1})
            self.low_product_id = 26
            _insert(conn, "customers", {
                "name": "Test Customer", "phone": "01700000001",
                "email": "test@example.invalid"})
            _insert(conn, "customers", {
                "name": "Second Customer", "phone": "01700000002"})
            # Two real sales today (used by dashboard + customer due).
            # sale 1: product 1 x2 @101 = 202, unpaid (due 202)
            # sale 2: product 2 x3 @102 = 306, fully paid (due 0)
            s1 = _insert(conn, "sales", {
                "invoice_no": "INV-SEED-1", "customer_id": 1,
                "total_amount": 202, "discount": 0, "tax": 0,
                "paid_amount": 0, "due_amount": 202,
                "payment_method": "due", "status": "completed",
                "created_at": TODAY})
            _insert(conn, "sale_items", {
                "sale_id": s1, "product_id": 1, "quantity": 2,
                "unit_price": 101, "total_price": 202})
            s2 = _insert(conn, "sales", {
                "invoice_no": "INV-SEED-2", "customer_id": 1,
                "total_amount": 306, "discount": 0, "tax": 0,
                "paid_amount": 306, "due_amount": 0,
                "payment_method": "cash", "status": "completed",
                "created_at": TODAY})
            _insert(conn, "sale_items", {
                "sale_id": s2, "product_id": 2, "quantity": 3,
                "unit_price": 102, "total_price": 306})
            conn.commit()
        finally:
            conn.close()
        self.app = create_app(self.db_path, jwt_secret=JWT_SECRET)
        self.client = self.app.test_client()
        self._tokens = {}

    def tearDown(self):
        self.tmp.cleanup()

    # -- helpers ---------------------------------------------------------
    # Tokens are cached per user per test: bcrypt verification is slow
    # and logging in on every request would make the suite needlessly
    # slow. Login behaviour itself is covered by the login tests.
    def _token(self, username="admin", password=None):
        if password is None and username in self._tokens:
            return self._tokens[username]
        password = password or "%sPass123" % username.capitalize()
        resp = self.client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": password})
        self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
        token = resp.get_json()["token"]
        if password == "%sPass123" % username.capitalize():
            self._tokens[username] = token
        return token

    def _headers(self, username="admin"):
        return {"Authorization": "Bearer %s" % self._token(username)}

    def _get(self, path, username="admin", **kw):
        return self.client.get(path, headers=self._headers(username), **kw)

    # -- login -----------------------------------------------------------
    def test_login_success_returns_jwt_with_sub_and_role(self):
        resp = self.client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "AdminPass123"})
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertTrue(body["success"])
        self.assertIn("token", body)
        self.assertNotIn("password_hash", resp.get_data(as_text=True))
        payload = jwt.decode(body["token"], JWT_SECRET,
                             algorithms=["HS256"])
        self.assertEqual(payload["sub"], "admin")
        self.assertEqual(payload["role"], "admin")
        self.assertEqual(body["user"], {"username": "admin",
                                        "role": "admin"})

    def test_login_wrong_password_is_401(self):
        resp = self.client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "wrong-password"})
        self.assertEqual(resp.status_code, 401)
        self.assertFalse(resp.get_json()["success"])

    def test_login_unknown_user_is_401(self):
        resp = self.client.post(
            "/api/v1/auth/login",
            json={"username": "nobody", "password": "whatever"})
        self.assertEqual(resp.status_code, 401)

    def test_login_missing_fields_is_400(self):
        for body in ({}, {"username": "admin"}, {"password": "x"}):
            resp = self.client.post("/api/v1/auth/login", json=body)
            self.assertEqual(resp.status_code, 400, body)

    # -- auth required ---------------------------------------------------
    def test_unauthenticated_request_is_401(self):
        for path in ("/api/v1/products", "/api/v1/sales",
                     "/api/v1/customers", "/api/v1/dashboard/summary",
                     "/api/v1/health", "/api/v1/stock"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 401, path)
            self.assertFalse(resp.get_json()["success"])

    def test_invalid_token_is_401(self):
        resp = self.client.get(
            "/api/v1/products",
            headers={"Authorization": "Bearer not-a-real-token"})
        self.assertEqual(resp.status_code, 401)

    def test_expired_token_is_401(self):
        past = datetime.now(timezone.utc) - timedelta(hours=2)
        token = jwt.encode(
            {"sub": "admin", "role": "admin", "iat": past, "exp": past},
            JWT_SECRET, algorithm="HS256")
        resp = self.client.get(
            "/api/v1/products",
            headers={"Authorization": "Bearer %s" % token})
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.get_json()["error"], "token_expired")

    def test_health_ok_with_token(self):
        resp = self._get("/api/v1/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["data"]["status"], "ok")

    # -- roles -----------------------------------------------------------
    def test_viewer_write_is_403(self):
        resp = self.client.post(
            "/api/v1/sales", headers=self._headers("viewer"),
            json={"items": [{"product_id": 3, "quantity": 1}]})
        self.assertEqual(resp.status_code, 403)

    def test_manager_can_access_users(self):
        # Manager has full read (only the read-only viewer is barred).
        resp = self._get("/api/v1/users", username="manager")
        self.assertEqual(resp.status_code, 200)

    def test_viewer_cannot_access_users(self):
        resp = self._get("/api/v1/users", username="viewer")
        self.assertEqual(resp.status_code, 403)

    def test_admin_users_list_has_no_password_hashes(self):
        resp = self._get("/api/v1/users", username="admin")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["total"], 4)
        self.assertNotIn("password_hash", resp.get_data(as_text=True))
        self.assertEqual({u["username"] for u in body["items"]},
                         {"owner", "admin", "manager", "viewer"})

    def test_services_endpoint_is_honest_404_without_table(self):
        # v5 online schema has no services table: honest 404, never fake.
        for username in ("viewer", "manager"):
            resp = self._get("/api/v1/services", username=username)
            self.assertEqual(resp.status_code, 404, username)
            self.assertFalse(resp.get_json()["success"])

    # -- pagination ------------------------------------------------------
    def test_pagination_math(self):
        resp = self._get("/api/v1/products?page=2&per_page=10")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(len(body["items"]), 10)
        self.assertEqual(body["page"], 2)
        self.assertEqual(body["per_page"], 10)
        self.assertEqual(body["total"], 26)
        self.assertEqual(body["pages"], 3)
        resp1 = self._get("/api/v1/products?page=1&per_page=10")
        resp3 = self._get("/api/v1/products?page=3&per_page=10")
        ids1 = {p["id"] for p in resp1.get_json()["items"]}
        ids3 = {p["id"] for p in resp3.get_json()["items"]}
        self.assertEqual(len(resp3.get_json()["items"]), 6)
        self.assertFalse(ids1 & ids3)

    def test_pagination_clamps_per_page_to_100(self):
        resp = self._get("/api/v1/products?per_page=200")
        body = resp.get_json()
        self.assertEqual(body["per_page"], 100)
        self.assertEqual(len(body["items"]), 26)

    def test_pagination_invalid_is_400(self):
        self.assertEqual(
            self._get("/api/v1/products?page=0").status_code, 400)
        self.assertEqual(
            self._get("/api/v1/products?per_page=abc").status_code, 400)

    # -- dashboard -------------------------------------------------------
    def test_dashboard_summary_matches_seeded_rows(self):
        resp = self._get("/api/v1/dashboard/summary")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()["data"]
        # Seeded: 202 + 306 = 508; 2 sales; COGS 2*51 + 3*52 = 258;
        # due outstanding 202; exactly 1 low-stock product.
        self.assertEqual(data["total_sales"], 508.0)
        self.assertEqual(data["sales_count"], 2)
        self.assertEqual(data["total_orders"], 2)
        self.assertEqual(data["total_profit"], 250.0)
        self.assertEqual(data["due_total"], 202.0)
        self.assertEqual(data["low_stock_count"], 1)
        # Second call reads the stored precomputed row: same numbers.
        data2 = self._get("/api/v1/dashboard/summary").get_json()["data"]
        self.assertEqual(data2["total_sales"], 508.0)
        self.assertEqual(data2["sales_count"], 2)
        conn = get_conn(self.db_path)
        try:
            row = conn.execute(
                "SELECT * FROM dashboard_summary WHERE date = ?",
                (datetime.now().strftime("%Y-%m-%d"),)).fetchone()
        finally:
            conn.close()
        self.assertIsNotNone(row)
        self.assertEqual(float(row["total_sales"]), 508.0)
        self.assertEqual(int(row["total_orders"]), 2)

    def test_dashboard_profit_hidden_from_viewer_only(self):
        data = self._get("/api/v1/dashboard/summary",
                         username="viewer").get_json()["data"]
        self.assertNotIn("total_profit", data)
        self.assertNotIn("gross_profit", data)
        self.assertIn("total_sales", data)
        for username in ("admin", "manager", "owner"):
            staff = self._get("/api/v1/dashboard/summary",
                              username=username).get_json()["data"]
            self.assertIn("total_profit", staff, username)

    def test_empty_db_returns_empty_lists_and_zero_dashboard(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "empty.db")
            init_online_db(path)
            create_api_user(path, "admin", "AdminPass123", "admin")
            app = create_app(path, jwt_secret=JWT_SECRET)
            client = app.test_client()
            token = client.post(
                "/api/v1/auth/login",
                json={"username": "admin",
                      "password": "AdminPass123"}).get_json()["token"]
            headers = {"Authorization": "Bearer %s" % token}
            products = client.get("/api/v1/products",
                                  headers=headers).get_json()
            self.assertEqual(products["items"], [])
            self.assertEqual(products["total"], 0)
            dash = client.get("/api/v1/dashboard/summary",
                              headers=headers).get_json()["data"]
            self.assertEqual(dash["total_sales"], 0.0)
            self.assertEqual(dash["sales_count"], 0)

    # -- products / stock / customers ------------------------------------
    def test_get_product_and_404(self):
        resp = self._get("/api/v1/products/1")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["data"]["name"], "Product 01")
        self.assertEqual(self._get("/api/v1/products/9999").status_code,
                         404)

    def test_stock_low_stock_flag(self):
        resp = self._get("/api/v1/stock?per_page=100")
        items = {p["id"]: p for p in resp.get_json()["items"]}
        self.assertTrue(items[self.low_product_id]["low_stock"])
        self.assertFalse(items[1]["low_stock"])
        self.assertEqual(items[self.low_product_id]["stock_quantity"], 2)

    def test_customer_detail_due_from_sales_ledger(self):
        resp = self._get("/api/v1/customers/1")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()["data"]
        self.assertEqual(data["due_amount"], 202.0)  # sale 1 unpaid
        self.assertEqual(data["sales_count"], 2)
        self.assertEqual(data["total_spent"], 508.0)
        self.assertEqual(self._get("/api/v1/customers/9999").status_code,
                         404)

    def test_get_sale_with_items(self):
        resp = self._get("/api/v1/sales/1")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()["data"]
        self.assertEqual(data["invoice_no"], "INV-SEED-1")
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["product_name"], "Product 01")
        self.assertEqual(self._get("/api/v1/sales/9999").status_code, 404)

    # -- sale creation ---------------------------------------------------
    def _sale_payload(self, **overrides):
        payload = {
            "customer_id": 2,
            "items": [{"product_id": 3, "quantity": 2},
                      {"product_id": 4, "quantity": 1}],
            "discount": 10,
            "tax": 5,
            "paid_amount": 200,
            "payment_method": "cash",
            # Deliberately wrong client totals: the server must ignore them.
            "total_amount": 1,
            "unit_price": 9999,
        }
        payload.update(overrides)
        return payload

    def _stock(self, product_id):
        conn = get_conn(self.db_path)
        try:
            row = conn.execute(
                "SELECT stock_quantity FROM products WHERE id = ?",
                (product_id,)).fetchone()
            return row[0]
        finally:
            conn.close()

    def _sale_count(self):
        conn = get_conn(self.db_path)
        try:
            return conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0]
        finally:
            conn.close()

    def test_create_sale_computes_server_side_totals_and_decrements_stock(self):
        before3, before4 = self._stock(3), self._stock(4)
        resp = self.client.post(
            "/api/v1/sales", headers=self._headers("manager"),
            json=self._sale_payload())
        self.assertEqual(resp.status_code, 201, resp.get_data(as_text=True))
        data = resp.get_json()["data"]
        # 2x103 + 1x104 = 310; -10 discount +5 tax = 305; paid 200.
        self.assertEqual(data["total_amount"], 305.0)
        self.assertEqual(data["paid_amount"], 200.0)
        self.assertEqual(data["due_amount"], 105.0)
        self.assertEqual(len(data["items"]), 2)
        self.assertEqual(self._stock(3), before3 - 2)
        self.assertEqual(self._stock(4), before4 - 1)
        fetched = self._get("/api/v1/sales/%s" % data["id"],
                            username="manager").get_json()["data"]
        self.assertEqual(fetched["total_amount"], 305.0)
        self.assertEqual(len(fetched["items"]), 2)
        self.assertEqual(len(fetched["payments"]), 1)
        self.assertEqual(fetched["payments"][0]["status"], "completed")
        self.assertEqual(fetched["payments"][0]["amount"], 200.0)

    def test_create_sale_rejects_insufficient_stock_atomically(self):
        before = self._sale_count()
        stock_before = self._stock(self.low_product_id)
        resp = self.client.post(
            "/api/v1/sales", headers=self._headers("manager"),
            json={"items": [{"product_id": self.low_product_id,
                             "quantity": 5}]})
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.get_json()["error"], "insufficient_stock")
        self.assertEqual(self._sale_count(), before)
        self.assertEqual(self._stock(self.low_product_id), stock_before)

    def test_create_sale_rejects_unknown_product_and_overpayment(self):
        resp = self.client.post(
            "/api/v1/sales", headers=self._headers("manager"),
            json={"items": [{"product_id": 9999, "quantity": 1}]})
        self.assertEqual(resp.status_code, 400)
        resp = self.client.post(
            "/api/v1/sales", headers=self._headers("manager"),
            json=self._sale_payload(paid_amount=99999))
        self.assertEqual(resp.status_code, 400)

    def test_create_sale_is_idempotent(self):
        headers = self._headers("manager")
        headers["Idempotency-Key"] = "key-abc-123"
        first = self.client.post("/api/v1/sales", headers=headers,
                                 json=self._sale_payload())
        self.assertEqual(first.status_code, 201)
        sale_id = first.get_json()["data"]["id"]
        second = self.client.post("/api/v1/sales", headers=headers,
                                  json=self._sale_payload())
        self.assertEqual(second.status_code, 201)
        self.assertEqual(second.get_json()["data"]["id"], sale_id)
        self.assertEqual(self._sale_count(), 3)  # 2 seeded + 1 new
        # Same key, different payload -> 409.
        conflict = self.client.post(
            "/api/v1/sales", headers=headers,
            json=self._sale_payload(paid_amount=100))
        self.assertEqual(conflict.status_code, 409)

    # -- rate limiting ---------------------------------------------------
    def test_rate_limit_429_after_burst_and_reset(self):
        app = create_app(self.db_path, jwt_secret=JWT_SECRET,
                         rate_limit_per_minute=5)
        client = app.test_client()
        token = client.post(
            "/api/v1/auth/login",
            json={"username": "admin",
                  "password": "AdminPass123"}).get_json()["token"]
        headers = {"Authorization": "Bearer %s" % token}
        statuses = [client.get("/api/v1/health",
                               headers=headers).status_code
                    for _ in range(6)]
        self.assertEqual(statuses[:5], [200] * 5)
        self.assertEqual(statuses[5], 429)
        resp = client.get("/api/v1/health", headers=headers)
        self.assertEqual(resp.status_code, 429)
        self.assertIn("Retry-After", resp.headers)
        self.assertEqual(resp.get_json()["error"], "rate_limited")
        reset_rate_limits(app)
        self.assertEqual(client.get("/api/v1/health",
                                    headers=headers).status_code, 200)

    # -- errors ----------------------------------------------------------
    def test_unknown_route_is_json_404_without_stack_trace(self):
        resp = self._get("/api/v1/nope")
        self.assertEqual(resp.status_code, 404)
        body = resp.get_json()
        self.assertFalse(body["success"])
        self.assertEqual(body["error"], "not_found")
        self.assertNotIn("Traceback", resp.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
