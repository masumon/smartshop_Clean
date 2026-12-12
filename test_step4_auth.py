"""Step 4 auth tests: roles/permissions, employees, lockout, first-login
password change, session lock/unlock/timeout, permission-gated auth API.

Run: ENVIRONMENT=development python -m unittest test_step4_auth -v

The DB scenario runs in a subprocess against a temp DATABASE_PATH with an
env-supplied admin (same isolation pattern as test_step1_honesty), so it
never touches the real shop database and works whether or not the Step 4
users columns (must_change_password/failed_login_attempts/locked_until/
last_login_at) have landed yet.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault('ENVIRONMENT', 'development')
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


class TestPermissionMatrixDefaults(unittest.TestCase):
    """Matrix checks that need no DB (permissions as data)."""

    def test_cashier_cannot_settings_or_profit(self):
        from auth.permissions import role_has_permission
        self.assertTrue(role_has_permission('Cashier', 'create_sale'))
        for perm in ('manage_settings', 'settings', 'view_profit_report',
                     'reports_profit', 'manage_roles', 'create_user',
                     'export_report'):
            self.assertFalse(role_has_permission('Cashier', perm), perm)

    def test_viewer_read_only(self):
        from auth.permissions import get_default_roles, role_has_permission
        self.assertTrue(role_has_permission('Viewer', 'read_product'))
        self.assertTrue(role_has_permission('Viewer', 'view_report'))
        for perm in get_default_roles()['Viewer']:
            for action in ('create', 'update', 'delete', 'manage', 'export'):
                self.assertNotIn(action, perm)
        self.assertFalse(role_has_permission('Viewer', 'view_profit_report'))

    def test_inventory_stock_and_service_service(self):
        from auth.permissions import role_has_permission
        for perm in ('view_stock', 'manage_stock', 'manage_inventory',
                     'update_product'):
            self.assertTrue(role_has_permission('Inventory', perm), perm)
        self.assertFalse(role_has_permission('Inventory', 'create_sale'))
        for perm in ('view_service', 'create_service', 'update_service',
                     'manage_service'):
            self.assertTrue(role_has_permission('Service', perm), perm)
        self.assertFalse(role_has_permission('Service', 'manage_settings'))
        self.assertFalse(role_has_permission('Service', 'view_profit_report'))

    def test_admin_manager_and_locked_permission(self):
        from auth.permissions import role_has_permission
        for perm in ('manage_settings', 'manage_roles', 'manage_users',
                     'view_profit_report', 'create_sale'):
            self.assertTrue(role_has_permission('Admin', perm), perm)
        self.assertFalse(role_has_permission('Admin', 'modify_developer_info'))
        self.assertTrue(role_has_permission('Manager', 'view_profit_report'))
        self.assertFalse(role_has_permission('Manager', 'manage_settings'))
        self.assertFalse(role_has_permission('Manager', 'manage_roles'))

    def test_security_permission_manager_roles(self):
        from security.permission_manager import Permission, PermissionManager
        cashier = PermissionManager('Cashier')
        self.assertTrue(cashier.has_permission(Permission.CREATE_SALE))
        self.assertFalse(cashier.has_permission(Permission.EDIT_SETTINGS))
        self.assertFalse(cashier.has_permission(Permission.VIEW_PROFIT_REPORT))
        self.assertTrue(PermissionManager('Inventory')
                        .has_permission(Permission.MANAGE_STOCK))
        self.assertTrue(PermissionManager('Service')
                        .has_permission(Permission.CREATE_SERVICE))
        self.assertFalse(PermissionManager('Viewer')
                         .has_permission(Permission.CREATE_SALE))
        self.assertTrue(PermissionManager('Admin')
                        .has_permission(Permission.MANAGE_SETTINGS))


WORKER = r'''
import time
from datetime import datetime, timedelta

from db import get_db
from auth._common import recent_audit_events, user_columns
from auth.login import get_login_manager
from auth.permissions import get_permission_manager
from auth.role import get_role_manager
from auth.session import SessionManager, get_session_manager
from auth.user import get_user_manager

db = get_db()
lm = get_login_manager()
um = get_user_manager()
rm = get_role_manager()
pm = get_permission_manager()
columns = user_columns(db)
print("COLUMNS", ",".join(sorted(
    columns & {"must_change_password", "failed_login_attempts",
               "locked_until", "last_login_at"})) or "none")

# --- env admin: first login must change password ---------------------------
result = lm.login("admin", "owner-chosen-pass")
assert result["success"], result
assert result["must_change_password"] is True, result
assert result["user"]["role_name"] == "Admin", result
assert lm.change_password("owner-chosen-pass", "AdminNew#123")["success"]
lm.logout()
result = lm.login("admin", "AdminNew#123")
assert result["success"] and result["must_change_password"] is False, result
admin_id = result["user"]["id"]
lm.logout()
print("MARK admin_first_login")

# --- canonical + custom roles ----------------------------------------------
role_names = {r["name"] for r in rm.get_all_roles()}
assert {"Admin", "Manager", "Cashier", "Inventory", "Service",
        "Viewer"} <= role_names, role_names
custom = rm.create_role("StockViewer", "custom",
                        ["read_product", "view_stock"],
                        actor_id=admin_id, actor_username="admin")
assert custom["success"], custom
assert not rm.create_role("StockViewer", "", ["read_product"])["success"]
assert not rm.create_role("BadRole", "", ["no_such_permission"])["success"]
updated = rm.update_role(custom["id"], permissions=["read_product", "list_products"],
                         actor_id=admin_id, actor_username="admin")
assert updated["success"], updated
assert set(updated["role"]["permissions_list"]) == {"read_product", "list_products"}
assert not rm.delete_role(rm.get_role_by_name("Cashier")["id"])["success"]
print("MARK roles")

# --- create employees (own IDs) ---------------------------------------------
def make(username, role):
    r = um.create_user(username, "TempPass#123", username.title(),
                       role=role, actor_id=admin_id, actor_username="admin")
    assert r["success"], r
    assert "password" not in r["user"], r
    return r["user_id"]

cashier_id = make("cashier1", "Cashier")
viewer_id = make("viewer1", "Viewer")
inv_id = make("inv1", "Inventory")
svc_id = make("svc1", "Service")
mgr_id = make("mgr1", "Manager")
assert len({cashier_id, viewer_id, inv_id, svc_id, mgr_id}) == 5
assert not um.create_user("cashier1", "TempPass#123", "Dup", role="Cashier")["success"]
print("MARK employees")

# --- permission matrix against real users -----------------------------------
assert pm.user_has_permission(cashier_id, "create_sale")
for perm in ("manage_settings", "settings", "view_profit_report",
             "reports_profit", "manage_roles"):
    assert not pm.user_has_permission(cashier_id, perm), perm
assert pm.user_has_permission(viewer_id, "read_product")
for perm in ("create_sale", "create_product", "update_customer",
             "delete_sale", "manage_stock", "export_report",
             "view_profit_report", "manage_settings"):
    assert not pm.user_has_permission(viewer_id, perm), perm
assert pm.user_has_permission(inv_id, "manage_stock")
assert pm.user_has_permission(inv_id, "view_stock")
assert not pm.user_has_permission(inv_id, "create_sale")
assert pm.user_has_permission(svc_id, "create_service")
assert pm.user_has_permission(svc_id, "manage_service")
assert not pm.user_has_permission(svc_id, "view_profit_report")
assert pm.user_has_permission(mgr_id, "view_profit_report")
assert not pm.user_has_permission(mgr_id, "manage_settings")
assert pm.user_has_permission(admin_id, "manage_settings")
assert not pm.user_has_permission(admin_id, "modify_developer_info")
from security.permission_manager import PermissionManager as SecPM
assert SecPM("StockViewer").has_permission("read_product")
assert not SecPM("StockViewer").has_permission("create_sale")
print("MARK matrix")

# --- must-change-password flow ----------------------------------------------
result = lm.login("cashier1", "TempPass#123")
assert result["success"] and result["must_change_password"] is True, result
assert not lm.change_password("wrong-old", "CashierNew#123")["success"]
assert not lm.change_password("TempPass#123", "weak")["success"]
assert not lm.change_password("TempPass#123", "TempPass#123")["success"]
assert lm.change_password("TempPass#123", "CashierNew#123")["success"]
lm.logout()
assert not lm.login("cashier1", "TempPass#123")["success"]
result = lm.login("cashier1", "CashierNew#123")
assert result["success"] and result["must_change_password"] is False, result
cashier_session = result["session_id"]
print("MARK must_change")

# --- session lock / unlock ----------------------------------------------------
sm = get_session_manager()
assert lm.lock_session()["success"]
assert sm.is_locked(cashier_session)
assert sm.peek_session(cashier_session) is not None  # lock keeps session
assert sm.get_user_info(cashier_session) is None
assert not lm.unlock_session("wrong-password")["success"]
assert sm.is_locked(cashier_session)
assert lm.unlock_session("CashierNew#123")["success"]
assert not sm.is_locked(cashier_session)
assert sm.get_user_info(cashier_session)["username"] == "cashier1"
lm.logout()
print("MARK session_lock")

# --- session timeout ------------------------------------------------------------
short = SessionManager(default_timeout_seconds=0.05)
sid = short.create_session(999, "timer", "Timer", None)
assert short.get_session(sid) is not None
time.sleep(0.08)
assert short.get_session(sid) is None
sid2 = sm.create_session(cashier_id, "cashier1", "Cashier1", None)
sm.peek_session(sid2).last_activity = datetime.now() - timedelta(minutes=31)
assert sm.get_session(sid2) is None
print("MARK session_timeout")

# --- disabled employee cannot login; sessions invalidated -----------------------
inv_login = lm.login("inv1", "TempPass#123")
assert inv_login["success"], inv_login
assert um.disable_user(inv_id, actor_id=admin_id,
                       actor_username="admin")["success"]
assert sm.peek_session(inv_login["session_id"]) is None
disabled = lm.login("inv1", "TempPass#123")
assert not disabled["success"] and disabled.get("error") == "account_disabled", disabled
assert not pm.user_has_permission(inv_id, "manage_stock")
assert um.enable_user(inv_id, actor_id=admin_id,
                      actor_username="admin")["success"]
assert lm.login("inv1", "TempPass#123")["success"]
lm.logout()
print("MARK disabled")

# --- failed-login lockout ---------------------------------------------------------
lock_id = make("lockme", "Cashier")
for attempt in range(1, 5):
    r = lm.login("lockme", "WrongPass#123")
    assert not r["success"] and not r.get("locked"), (attempt, r)
    assert r["attempts_remaining"] == 5 - attempt, r
r = lm.login("lockme", "WrongPass#123")
assert not r["success"] and r.get("locked") is True, r
assert r.get("locked_until"), r
r = lm.login("lockme", "TempPass#123")  # correct password, still locked
assert not r["success"] and r.get("locked") is True, r
if "failed_login_attempts" in columns:
    row = db.fetch_one("SELECT * FROM users WHERE id = ?", (lock_id,))
    assert int(row["failed_login_attempts"]) >= 5, row
    assert row["locked_until"], row
    print("MARK lockout_persisted")
assert um.unlock_user(lock_id, actor_id=admin_id,
                      actor_username="admin")["success"]
assert lm.login("lockme", "TempPass#123")["success"]
lm.logout()
print("MARK lockout")

# --- role change ------------------------------------------------------------------
assert um.set_role(viewer_id, "Cashier", actor_id=admin_id,
                   actor_username="admin")["success"]
assert pm.user_has_permission(viewer_id, "create_sale")
assert um.set_role(viewer_id, "Viewer", actor_id=admin_id,
                   actor_username="admin")["success"]
assert not pm.user_has_permission(viewer_id, "create_sale")
# custom role in use cannot be deleted
assert um.set_role(viewer_id, "StockViewer", actor_id=admin_id,
                   actor_username="admin")["success"]
assert not rm.delete_role(custom["id"])["success"]
assert um.set_role(viewer_id, "Viewer", actor_id=admin_id,
                   actor_username="admin")["success"]
assert rm.delete_role(custom["id"], actor_id=admin_id,
                      actor_username="admin")["success"]
print("MARK role_change")

# --- reset password forces change again ---------------------------------------------
assert um.reset_password(svc_id, "ResetPass#123", actor_id=admin_id,
                         actor_username="admin")["success"]
r = lm.login("svc1", "ResetPass#123")
assert r["success"] and r["must_change_password"] is True, r
lm.logout()
print("MARK reset")

# --- auth API: permission checks enforced ---------------------------------------------
from flask import Flask
from api.auth_api import auth_bp
app = Flask(__name__)
app.secret_key = "test-only"
app.register_blueprint(auth_bp)
client = app.test_client()

resp = client.post("/login", json={"username": "cashier1",
                                   "password": "CashierNew#123"})
assert resp.status_code == 200, resp.get_json()
cashier_token = resp.get_json()["session_id"]
resp = client.get("/users", headers={"Authorization": f"Bearer {cashier_token}"})
assert resp.status_code == 403, resp.get_json()
resp = client.post("/roles", json={"name": "Nope", "permissions": []},
                   headers={"Authorization": f"Bearer {cashier_token}"})
assert resp.status_code == 403, resp.get_json()
resp = client.get("/users")  # no identity at all (fresh client session)
client2 = app.test_client()
assert client2.get("/users").status_code == 401

resp = client.post("/login", json={"username": "admin",
                                   "password": "AdminNew#123"})
assert resp.status_code == 200, resp.get_json()
admin_token = resp.get_json()["session_id"]
resp = client.get("/users", headers={"Authorization": f"Bearer {admin_token}"})
assert resp.status_code == 200 and resp.get_json()["users"], resp.get_json()
resp = client.post("/users", json={"username": "apiuser",
                                   "password": "TempPass#123",
                                   "full_name": "Api User", "role": "Viewer"},
                   headers={"Authorization": f"Bearer {admin_token}"})
assert resp.status_code == 201, resp.get_json()
resp = client.post("/roles", json={"name": "ApiRole",
                                   "permissions": ["read_product"]},
                   headers={"Authorization": f"Bearer {admin_token}"})
assert resp.status_code == 201, resp.get_json()

# locked session blocked, unlock needs the owner's password
assert client.post("/lock", json={"session_id": cashier_token}).status_code == 200
resp = client.get("/me", headers={"Authorization": f"Bearer {cashier_token}"})
assert resp.status_code == 423, resp.get_json()
resp = client.post("/unlock", json={"session_id": cashier_token,
                                    "password": "wrong-password"})
assert resp.status_code == 401, resp.get_json()
resp = client.post("/unlock", json={"session_id": cashier_token,
                                    "password": "CashierNew#123"})
assert resp.status_code == 200, resp.get_json()
resp = client.get("/me", headers={"Authorization": f"Bearer {cashier_token}"})
assert resp.status_code == 200, resp.get_json()

# must-change employee blocked from protected routes until changed
resp = client2.post("/login", json={"username": "apiuser",
                                    "password": "TempPass#123"})
assert resp.status_code == 200 and resp.get_json()["must_change_password"], resp.get_json()
api_token = resp.get_json()["session_id"]
resp = client2.get("/users", headers={"Authorization": f"Bearer {api_token}"})
assert resp.status_code == 403, resp.get_json()
assert resp.get_json().get("error") == "password_change_required", resp.get_json()
resp = client2.post("/change-password",
                    json={"old_password": "TempPass#123",
                          "new_password": "ApiUserNew#123"},
                    headers={"Authorization": f"Bearer {api_token}"})
assert resp.status_code == 200, resp.get_json()
resp = client2.get("/users", headers={"Authorization": f"Bearer {api_token}"})
assert resp.status_code == 403, resp.get_json()  # Viewer: forbidden, not must-change
assert resp.get_json().get("error") == "forbidden", resp.get_json()
print("MARK api")

# --- audit trail ---------------------------------------------------------------------
events = {e["event"] for e in recent_audit_events()}
for expected in ("login", "logout", "login_failed", "account_locked",
                 "session_lock", "session_unlock", "session_unlock_failed",
                 "user_create", "user_disable", "user_enable",
                 "role_create", "role_change", "password_change",
                 "password_reset"):
    assert expected in events, (expected, sorted(events))
print("MARK audit")
# When core.audit + audit_log exist, rows must really be written.
tables = {r["name"] for r in db.fetch_all(
    "SELECT name FROM sqlite_master WHERE type='table'")}
if "audit_log" in tables:
    actions = {r["action"] for r in db.fetch_all(
        "SELECT DISTINCT action FROM audit_log")}
    for expected in ("login", "login_failed", "account_locked",
                     "session_lock", "session_unlock", "user_create",
                     "user_disable", "role_change"):
        assert expected in actions, (expected, sorted(actions))
    print("MARK audit_db")
print("WORKER_OK")
'''


class TestAuthScenarioTempDb(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        env = dict(os.environ)
        env.update({
            'ENVIRONMENT': 'development',
            'DATABASE_PATH': os.path.join(cls.tmp.name, 'step4.db'),
            'ADMIN_USERNAME': 'admin',
            'ADMIN_PASSWORD': 'owner-chosen-pass',
            'BCRYPT_ROUNDS': '4',
            'MAX_FAILED_LOGIN_ATTEMPTS': '5',
            'LOGIN_LOCKOUT_MINUTES': '15',
        })
        cls.result = subprocess.run(
            [sys.executable, '-c', WORKER], cwd=str(ROOT), env=env,
            capture_output=True, text=True, timeout=300)
        cls.output = cls.result.stdout

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def _assert_marker(self, marker):
        self.assertEqual(
            self.result.returncode, 0,
            f"worker failed\nSTDOUT:\n{self.output}\nSTDERR:\n{self.result.stderr}")
        self.assertIn(f"MARK {marker}", self.output)

    def test_admin_first_login(self):
        self._assert_marker('admin_first_login')

    def test_roles_and_custom_role_crud(self):
        self._assert_marker('roles')

    def test_create_employees(self):
        self._assert_marker('employees')

    def test_permission_matrix(self):
        self._assert_marker('matrix')

    def test_must_change_password_flow(self):
        self._assert_marker('must_change')

    def test_session_lock_unlock(self):
        self._assert_marker('session_lock')

    def test_session_timeout(self):
        self._assert_marker('session_timeout')

    def test_disabled_cannot_login(self):
        self._assert_marker('disabled')

    def test_failed_login_lockout(self):
        self._assert_marker('lockout')

    def test_role_change(self):
        self._assert_marker('role_change')

    def test_reset_password(self):
        self._assert_marker('reset')

    def test_auth_api_permissions(self):
        self._assert_marker('api')

    def test_audit_events(self):
        self._assert_marker('audit')
        # audit_db marker is emitted when core.audit/audit_log are present;
        # lockout_persisted when the Step 4 users columns are present.
        if 'COLUMNS none' not in self.output:
            self.assertIn('MARK audit_db', self.output)
            self.assertIn('MARK lockout_persisted', self.output)


if __name__ == '__main__':
    unittest.main()
