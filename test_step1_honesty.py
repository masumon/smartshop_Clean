"""Step 1 honesty tests: no fake login/data/success, fail-closed secrets.

Run: ENVIRONMENT=development python -m unittest test_step1_honesty -v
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


def assert_pending(testcase, result):
    testcase.assertIsInstance(result, dict)
    testcase.assertFalse(result.get('success'), result)
    testcase.assertEqual(result.get('status'), 'connection_pending', result)


class TestStubsNeverClaimSuccess(unittest.TestCase):
    def test_payment_stubs_pending(self):
        from payment_gateway.bkash import bKashPayment
        from payment_gateway.gateway_core import PaymentGateway
        from payment_gateway.nagad import NagadPayment
        from payment_gateway.rocket import RocketPayment
        from payment_gateway.stripe import StripePayment

        assert_pending(self, bKashPayment().create_payment(100, 'INV-1'))
        assert_pending(self, bKashPayment().execute_payment('x'))
        assert_pending(self, bKashPayment().query_payment('x'))
        assert_pending(self, NagadPayment().create_payment(100, 'o1'))
        assert_pending(self, NagadPayment().verify_payment('x'))
        assert_pending(self, RocketPayment().create_payment(100, 'r1'))
        assert_pending(self, RocketPayment().verify_payment('x'))
        assert_pending(self, StripePayment().create_payment_intent(100))
        assert_pending(self, StripePayment().confirm_payment('x'))
        assert_pending(self, PaymentGateway().process_payment(100, 'bkash', {}))
        assert_pending(self, PaymentGateway().verify_payment('x'))

    def test_sync_sms_ai_export_email_mobile_pending(self):
        from ai_module.ai_assistant import AIAssistant
        from ai_module.ai_sales_insights import get_customer_segmentation, get_sales_prediction
        from ai_module.ai_stock_prediction import predict_stock_demand
        # NOTE (Step 6): backup_module.scheduler.schedule_backup() is no
        # longer a stub -- the daily scheduler is real now, covered by
        # test_step6_backup (schedule_backup reports real scheduler status).
        from cloud_sync.cloud_client import CloudClient
        from cloud_sync.sync_engine import DataSyncEngine
        from mobile_app.auth_bridge import authenticate_mobile_user
        from notification_module.email_notifier import send_email
        from sms_module.sms_notifier import SMSNotifier
        from sms_module.sms_provider import SMSProvider
        from sms_module.sms_scheduler import schedule_sms

        # NOTE (Step 8): the sync engine is real now (outbox pattern),
        # covered by test_step8_sync. sync_to_cloud queues offline
        # instead of faking a send, and sync_data with no online
        # client configured honestly reports connection_pending while
        # keeping the queue. Use a temp DB so the shop DB is untouched.
        with tempfile.TemporaryDirectory() as tmp:
            engine = DataSyncEngine(local_db_path=str(Path(tmp) / 'pos.db'))
            queued = engine.sync_to_cloud('SALE', {'invoice_no': 'INV-1'})
            self.assertTrue(queued.get('success'), queued)
            self.assertEqual(queued.get('status'), 'queued', queued)
            assert_pending(self, engine.sync_data())
            self.assertEqual(engine.get_sync_status()['pending'], 1)
        assert_pending(self, CloudClient().upload('x'))
        assert_pending(self, CloudClient().download('x'))
        assert_pending(self, SMSProvider().send_sms('01700000000', 'hi'))
        assert_pending(self, SMSNotifier().send_sms('01700000000', 'hi'))
        assert_pending(self, schedule_sms('01700000000', 'hi', '2026-01-01'))
        assert_pending(self, AIAssistant().get_recommendation('q'))
        assert_pending(self, AIAssistant().analyze_sales([]))
        assert_pending(self, get_sales_prediction())
        assert_pending(self, get_customer_segmentation())
        assert_pending(self, predict_stock_demand(1))
        assert_pending(self, send_email('a@example.com', 's', 'b'))
        assert_pending(self, authenticate_mobile_user('any-token'))
        # NOTE (Step 6): PDF/Excel export used to be pending stubs and were
        # asserted here; they are now real (see test_step6_reports.py),
        # so they are deliberately NOT asserted pending any more.


class TestCloudEntryHonesty(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import main_gcp
        cls.client = main_gcp.app.test_client()

    def test_wrong_login_fails(self):
        resp = self.client.post('/api/login', json={'username': 'nobody', 'password': 'wrong-pass'})
        self.assertEqual(resp.status_code, 401)
        self.assertFalse(resp.get_json()['success'])

    def test_empty_login_fails(self):
        resp = self.client.post('/api/login', json={})
        self.assertEqual(resp.status_code, 401)

    def test_data_endpoints_pending_no_demo(self):
        for path in ('/api/dashboard', '/api/products', '/api/customers', '/api/sales',
                     '/api/analytics/summary', '/api/reports/sales',
                     '/api/reports/inventory', '/api/v1/mobile/products/search'):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 501, path)
            body = resp.get_json()
            self.assertFalse(body['success'], path)
            self.assertEqual(body['status'], 'connection_pending', path)

    def test_payment_methods_external_disabled(self):
        resp = self.client.get('/api/payment/methods')
        self.assertEqual(resp.status_code, 200)
        methods = {m['id']: m for m in resp.get_json()['methods']}
        self.assertTrue(methods['cash']['enabled'])
        for name in ('bkash', 'nagad', 'rocket', 'stripe'):
            self.assertFalse(methods[name]['enabled'], name)

    def test_cors_not_allow_all(self):
        resp = self.client.get('/health', headers={'Origin': 'https://evil.example'})
        self.assertNotEqual(resp.headers.get('Access-Control-Allow-Origin'), '*')
        self.assertNotEqual(resp.headers.get('Access-Control-Allow-Origin'), 'https://evil.example')


class TestSourceHasNoKnownDanger(unittest.TestCase):
    def _read(self, rel):
        return (ROOT / rel).read_text(encoding='utf-8', errors='ignore')

    def test_no_mock_or_prefilled_login(self):
        for rel in ('ui/screen_login.py', 'ui/ui_login.py'):
            text = self._read(rel)
            self.assertNotIn('admin123', text, rel)
            self.assertNotIn('Mock validation', text, rel)
            self.assertNotIn('Simulate login', text, rel)

    def test_no_demo_data_or_token_in_cloud_entry(self):
        text = self._read('main_gcp.py')
        for needle in ('cloud-token', '25,500', '2,45,000', 'রহিম সাহেব', 'CORS(app)'):
            self.assertNotIn(needle, text, needle)
        self.assertIn("app.config['PROPAGATE_EXCEPTIONS'] = False", text)

    def test_no_predictable_secret(self):
        text = self._read('settings.py')
        self.assertNotIn('gethostname', text)
        self.assertNotIn('dev-', text.split('def get_required_secret')[1].split('API_SECRET_KEY')[0])


class TestFailClosedAndFirstRun(unittest.TestCase):
    def _run(self, code, env_extra):
        env = dict(os.environ)
        env.pop('API_SECRET_KEY', None)
        env.pop('JWT_SECRET_KEY', None)
        env.pop('ADMIN_PASSWORD', None)
        env.update(env_extra)
        return subprocess.run(
            [sys.executable, '-c', code], cwd=str(ROOT), env=env,
            capture_output=True, text=True, timeout=60,
        )

    def test_production_without_secrets_fails_closed(self):
        result = self._run('import settings', {'ENVIRONMENT': 'production'})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('API_SECRET_KEY', result.stderr)

    def test_no_default_admin_and_env_admin_login(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_rel = os.path.relpath(os.path.join(tmp, 'test.db'), ROOT)
            code = (
                "from db import get_db\n"
                "db = get_db()\n"
                "print(db.fetch_one('SELECT COUNT(*) AS c FROM users')['c'])\n"
            )
            result = self._run(code, {'ENVIRONMENT': 'development', 'DATABASE_PATH': db_rel})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip().splitlines()[-1], '0')

            code2 = (
                "from db import get_db\n"
                "from auth.login import get_login_manager\n"
                "db = get_db()\n"
                "print(db.fetch_one('SELECT COUNT(*) AS c FROM users')['c'])\n"
                "print(get_login_manager().login('admin', 'wrong-password')['success'])\n"
                "print(get_login_manager().login('admin', 'owner-chosen-pass')['success'])\n"
            )
            result2 = self._run(code2, {
                'ENVIRONMENT': 'development',
                'DATABASE_PATH': db_rel,
                'ADMIN_PASSWORD': 'owner-chosen-pass',
            })
            self.assertEqual(result2.returncode, 0, result2.stderr)
            lines = result2.stdout.strip().splitlines()
            self.assertEqual(lines[-3:], ['1', 'False', 'True'])


class TestNeutralizedApiAndTools(unittest.TestCase):
    def test_blueprints_pending_not_unauthenticated_data(self):
        from flask import Flask
        from api.customer_api import customer_bp
        from api.mobile_api import mobile_bp
        from api.order_api import order_bp
        from api.product_api import product_bp
        from api.sale_api import sale_bp
        app = Flask(__name__)
        for bp in (customer_bp, product_bp, sale_bp, order_bp, mobile_bp):
            app.register_blueprint(bp)
        client = app.test_client()
        for method, path in [('GET', '/customers'), ('GET', '/products'),
                             ('POST', '/sales'), ('GET', '/orders'),
                             ('GET', '/api/v1/mobile/products/search?q=ab'),
                             ('GET', '/api/v1/mobile/customers/by-phone/01700000000'),
                             ('POST', '/api/v1/mobile/sales/offline'),
                             ('POST', '/api/v1/mobile/sync/data')]:
            resp = client.open(path, method=method, json={})
            self.assertEqual(resp.status_code, 501, path)
            self.assertEqual(resp.get_json()['status'], 'connection_pending', path)

    def test_delivery_and_migration_placeholders_pending(self):
        from online_order_module.delivery_tracking import update_tracking
        from tools.db_migration import run_migration
        assert_pending(self, update_tracking('TRK-1', 'shipped'))
        assert_pending(self, run_migration('v1'))
        assert_pending(self, run_migration('v3'))


if __name__ == '__main__':
    unittest.main()
