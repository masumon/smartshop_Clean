"""Step 5 tests: quotation / service / warranty / loyalty are real
(offline local DB). Uses only temporary databases.

Run: ENVIRONMENT=development python -m unittest test_step5_quotation_service -v

Covers: quotation create with DB prices + expiry, convert-to-sale once
only (atomic, stock-checked, loyalty earned), service status flow
(received -> in_progress -> done -> delivered) with parts/cost,
warranty from sale with expiry + claim, loyalty earn/redeem (never
negative, ledger matches balance), permission gates per role, audit.
"""
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

os.environ.setdefault("ENVIRONMENT", "development")
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def make_db(path):
    from db import DatabaseManager

    with mock.patch.dict(os.environ):
        os.environ.pop("ADMIN_PASSWORD", None)
        return DatabaseManager(db_path=path)


class TempDbTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "test.db"
        self.db = make_db(self.db_path)
        from auth.role import RoleManager
        RoleManager(db=self.db).ensure_default_roles()
        self.admin_id = self._make_user("admin1", "Admin")
        self.manager_id = self._make_user("mgr1", "Manager")
        self.cashier_id = self._make_user("cashier1", "Cashier")
        self.viewer_id = self._make_user("viewer1", "Viewer")
        self.service_id_user = self._make_user("svc1", "Service")
        self.customer_id = self.db.execute(
            "INSERT INTO customers (name, phone, loyalty_points)"
            " VALUES ('Test Customer', '01700000001', 0)")
        # Phone: 1000 BDT, stock 5, 180-day product warranty.
        self.product_id = self.db.execute(
            "INSERT INTO products (name, sale_price, stock_quantity,"
            " warranty_days, is_active) VALUES ('Phone', 1000, 5, 180, 1)")
        # Charger: 500 BDT, stock 2, no product warranty.
        self.charger_id = self.db.execute(
            "INSERT INTO products (name, sale_price, stock_quantity,"
            " warranty_days, is_active) VALUES ('Charger', 500, 2, 0, 1)")
        from loyalty_module.loyalty import LoyaltyManager
        from quotation_module.quotation import QuotationManager
        from service.service import ServiceManager
        from warranty_module.warranty import WarrantyManager
        self.loyalty = LoyaltyManager(db=self.db)
        self.quotations = QuotationManager(db=self.db)
        self.services = ServiceManager(db=self.db)
        self.warranties = WarrantyManager(db=self.db)

    def tearDown(self):
        self.db.close()
        self._tmp.cleanup()

    def _make_user(self, username, role_name):
        role = self.db.fetch_one(
            "SELECT id FROM roles WHERE name = ?", (role_name,))
        assert role, f"role {role_name} not seeded"
        return self.db.execute(
            "INSERT INTO users (username, password, full_name, role_id,"
            " is_active) VALUES (?, 'x', ?, ?, 1)",
            (username, username.title(), role['id']))

    def _stock(self, product_id):
        return self.db.fetch_one(
            "SELECT stock_quantity FROM products WHERE id = ?",
            (product_id,))['stock_quantity']

    def _quotation(self, qty=2, product_id=None, user_id=None, **kwargs):
        return self.quotations.create_quotation(
            self.customer_id, user_id if user_id is not None
            else self.manager_id,
            [{'product_id': product_id or self.product_id,
              'quantity': qty}], **kwargs)

    def _sale_with_product(self, product_id=None, qty=1):
        """A real sale row (via quotation conversion) for warranty tests."""
        result = self._quotation(qty=qty, product_id=product_id)
        assert result['success'], result
        converted = self.quotations.convert_to_sale(
            result['quotation_id'], user_id=self.manager_id)
        assert converted['success'], converted
        return converted['sale_id']


class TestSchemaV7(TempDbTestCase):
    def test_step5_tables_columns_indexes(self):
        from db import CURRENT_SCHEMA_VERSION
        self.assertGreaterEqual(CURRENT_SCHEMA_VERSION, 7)
        self.assertEqual(self.db.get_schema_version(), CURRENT_SCHEMA_VERSION)
        tables = {r["name"] for r in self.db.fetch_all(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertIn("service_parts", tables)
        service_cols = {r["name"] for r in self.db.fetch_all(
            "PRAGMA table_info(services)")}
        self.assertTrue({"parts_cost", "delivered_at", "payment_method",
                         "paid_at", "paid_amount"} <= service_cols)
        quotation_cols = {r["name"] for r in self.db.fetch_all(
            "PRAGMA table_info(quotations)")}
        self.assertIn("converted_sale_id", quotation_cols)
        indexes = {r["name"] for r in self.db.fetch_all(
            "SELECT name FROM sqlite_master WHERE type='index'")}
        self.assertTrue({"idx_service_parts_service_id",
                         "idx_quotations_customer_id",
                         "idx_warranties_sale_id"} <= indexes)
        # Migration re-run is idempotent.
        self.db.init_database()
        self.assertEqual(self.db.get_schema_version(), CURRENT_SCHEMA_VERSION)


class TestQuotationCreate(TempDbTestCase):
    def test_create_uses_db_price_not_caller_price(self):
        result = self.quotations.create_quotation(
            self.customer_id, self.manager_id,
            [{'product_id': self.product_id, 'quantity': 2,
              'unit_price': 9999, 'price': 9999}],
            discount=100, tax=50, valid_days=30)
        self.assertTrue(result['success'], result)
        # 2 x 1000 (DB price) - 100 + 50 = 1950, never the caller's 9999.
        self.assertEqual(result['total_amount'], 1950)
        self.assertEqual(
            result['valid_until'],
            (date.today() + timedelta(days=30)).isoformat())
        items = self.db.fetch_all(
            "SELECT * FROM quotation_items WHERE quotation_id = ?",
            (result['quotation_id'],))
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['unit_price'], 1000)
        self.assertEqual(items[0]['total_price'], 2000)
        header = self.db.fetch_one(
            "SELECT * FROM quotations WHERE id = ?",
            (result['quotation_id'],))
        self.assertEqual(header['status'], 'pending')
        self.assertEqual(header['converted_to_sale'], 0)

    def test_create_rejects_bad_input_and_writes_nothing(self):
        before = self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM quotations")['c']
        cases = [
            dict(items=[]),
            dict(items=[{'product_id': self.product_id, 'quantity': 0}]),
            dict(items=[{'product_id': self.product_id, 'quantity': -1}]),
            dict(items=[{'product_id': 99999, 'quantity': 1}]),
            dict(items=[{'product_id': self.product_id, 'quantity': 1}],
                 discount=100000),
            dict(items=[{'product_id': self.product_id, 'quantity': 1}],
                 discount=-5),
            dict(items=[{'product_id': self.product_id, 'quantity': 1}],
                 valid_days=-1),
            dict(items=[{'quantity': 1}]),
        ]
        for kwargs in cases:
            result = self.quotations.create_quotation(
                self.customer_id, self.manager_id, **kwargs)
            self.assertFalse(result['success'], kwargs)
            self.assertIn('message', result)
        self.assertEqual(self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM quotations")['c'], before)

    def test_create_from_name_and_phone_ui_shape(self):
        result = self.quotations.create_quotation(
            customer_name='Test Customer', customer_phone='01700000001',
            items=[{'name': 'Phone', 'quantity': 1,
                    'unit_price': 5, 'total_price': 5}],
            valid_days=7)
        self.assertTrue(result['success'], result)
        self.assertEqual(result['total_amount'], 1000)

    def test_create_unknown_customer_fails(self):
        result = self.quotations.create_quotation(
            99999, self.manager_id,
            [{'product_id': self.product_id, 'quantity': 1}])
        self.assertFalse(result['success'])
        result = self.quotations.create_quotation(
            customer_name='Nobody', customer_phone='01999999999',
            items=[{'name': 'No Such Product', 'quantity': 1}])
        self.assertFalse(result['success'])

    def test_create_permission_gate(self):
        result = self.quotations.create_quotation(
            self.customer_id, self.cashier_id,
            [{'product_id': self.product_id, 'quantity': 1}])
        self.assertFalse(result['success'])
        result = self.quotations.create_quotation(
            self.customer_id, self.viewer_id,
            [{'product_id': self.product_id, 'quantity': 1}])
        self.assertFalse(result['success'])


class TestQuotationConvert(TempDbTestCase):
    def test_convert_creates_sale_checks_stock_and_earns_loyalty(self):
        created = self._quotation(qty=2, discount=100, tax=50)
        self.assertTrue(created['success'], created)
        result = self.quotations.convert_to_sale(
            created['quotation_id'], user_id=self.manager_id)
        self.assertTrue(result['success'], result)
        self.assertEqual(result['total_amount'], 1950)
        # 1950 BDT -> 19 loyalty points (1 per 100).
        self.assertEqual(result['points_earned'], 19)
        self.assertEqual(self.loyalty.get_customer_points(self.customer_id), 19)
        self.assertEqual(self._stock(self.product_id), 3)
        sale = self.db.fetch_one(
            "SELECT * FROM sales WHERE id = ?", (result['sale_id'],))
        self.assertEqual(sale['invoice_no'], result['invoice_no'])
        self.assertEqual(sale['total_amount'], 1950)
        self.assertEqual(sale['due_amount'], 0)
        lines = self.db.fetch_all(
            "SELECT * FROM sale_items WHERE sale_id = ?",
            (result['sale_id'],))
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]['quantity'], 2)
        quotation = self.db.fetch_one(
            "SELECT * FROM quotations WHERE id = ?",
            (created['quotation_id'],))
        self.assertEqual(quotation['status'], 'converted')
        self.assertEqual(quotation['converted_to_sale'], 1)
        self.assertEqual(quotation['converted_sale_id'], result['sale_id'])
        customer = self.db.fetch_one(
            "SELECT total_purchase FROM customers WHERE id = ?",
            (self.customer_id,))
        self.assertEqual(customer['total_purchase'], 1950)

    def test_convert_twice_only_once(self):
        created = self._quotation(qty=1)
        first = self.quotations.convert_to_sale(
            created['quotation_id'], user_id=self.manager_id)
        self.assertTrue(first['success'], first)
        self.assertEqual(self._stock(self.product_id), 4)
        second = self.quotations.convert_to_sale(
            created['quotation_id'], user_id=self.manager_id)
        self.assertFalse(second['success'])
        self.assertEqual(self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM sales")['c'], 1)
        self.assertEqual(self._stock(self.product_id), 4)
        self.assertEqual(self.loyalty.get_customer_points(self.customer_id), 10)

    def test_convert_insufficient_stock_fails_unchanged(self):
        # Quotation for 3 chargers (stock is only 2) can be written --
        # a quotation promises a price, it does not reserve stock --
        # but converting it must fail and change nothing.
        created = self._quotation(qty=3, product_id=self.charger_id)
        self.assertTrue(created['success'], created)
        result = self.quotations.convert_to_sale(
            created['quotation_id'], user_id=self.manager_id)
        self.assertFalse(result['success'])
        self.assertEqual(self._stock(self.charger_id), 2)
        self.assertEqual(self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM sales")['c'], 0)
        quotation = self.db.fetch_one(
            "SELECT status, converted_to_sale FROM quotations WHERE id = ?",
            (created['quotation_id'],))
        self.assertEqual(quotation['status'], 'pending')
        self.assertEqual(quotation['converted_to_sale'], 0)
        self.assertEqual(self.loyalty.get_customer_points(self.customer_id), 0)

    def test_convert_expired_fails(self):
        created = self._quotation(qty=1, valid_days=0)
        self.db.execute(
            "UPDATE quotations SET valid_until = ? WHERE id = ?",
            ((date.today() - timedelta(days=1)).isoformat(),
             created['quotation_id']))
        result = self.quotations.convert_to_sale(
            created['quotation_id'], user_id=self.manager_id)
        self.assertFalse(result['success'])
        self.assertEqual(self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM sales")['c'], 0)

    def test_convert_partial_payment_leaves_due(self):
        created = self._quotation(qty=1)
        result = self.quotations.convert_to_sale(
            created['quotation_id'], user_id=self.manager_id,
            paid_amount=400)
        self.assertTrue(result['success'], result)
        sale = self.db.fetch_one(
            "SELECT paid_amount, due_amount FROM sales WHERE id = ?",
            (result['sale_id'],))
        self.assertEqual((sale['paid_amount'], sale['due_amount']),
                         (400, 600))

    def test_convert_permission_gate(self):
        created = self._quotation(qty=1)
        result = self.quotations.convert_to_sale(
            created['quotation_id'], user_id=self.viewer_id)
        self.assertFalse(result['success'])
        self.assertEqual(self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM sales")['c'], 0)


class TestService(TempDbTestCase):
    def _job(self, **kwargs):
        kwargs.setdefault('service_charges', 300)
        kwargs.setdefault('parts', [
            {'part_name': 'Screen', 'quantity': 1, 'unit_cost': 800},
            {'part_name': 'Battery', 'quantity': 2, 'unit_cost': 500}])
        return self.services.create_service(
            self.customer_id, self.product_id, 'Cracked screen',
            user_id=self.service_id_user, **kwargs)

    def test_create_with_parts_and_total_cost(self):
        result = self._job()
        self.assertTrue(result['success'], result)
        self.assertEqual(result['parts_cost'], 1800)
        self.assertEqual(result['total_cost'], 2100)
        job = self.services.get_service(result['service_id'])
        self.assertEqual(job['status'], 'received')
        self.assertEqual(job['customer_name'], 'Test Customer')
        self.assertEqual(job['product_name'], 'Phone')
        self.assertEqual(job['total_cost'], 2100)
        self.assertEqual(
            [(p['part_name'], p['quantity'], p['total_cost'])
             for p in job['parts']],
            [('Screen', 1, 800), ('Battery', 2, 1000)])
        self.assertEqual(self.db.fetch_one(
            "SELECT parts_cost FROM services WHERE id = ?",
            (result['service_id'],))['parts_cost'], 1800)

    def test_status_flow_forward_and_illegal_jump(self):
        job = self._job()
        job_id = job['service_id']
        # received -> done is a jump: must go through in_progress.
        self.assertFalse(
            self.services.update_service_status(
                job_id, 'done', user_id=self.service_id_user)['success'])
        self.assertTrue(
            self.services.update_service_status(
                job_id, 'in_progress',
                user_id=self.service_id_user)['success'])
        self.assertTrue(
            self.services.update_service_status(
                job_id, 'waiting_parts',
                user_id=self.service_id_user)['success'])
        self.assertTrue(
            self.services.update_service_status(
                job_id, 'in_progress',
                user_id=self.service_id_user)['success'])
        self.assertTrue(
            self.services.update_service_status(
                job_id, 'done', user_id=self.service_id_user)['success'])
        row = self.db.fetch_one(
            "SELECT status, completed_at FROM services WHERE id = ?",
            (job_id,))
        self.assertEqual(row['status'], 'done')
        self.assertTrue(row['completed_at'])
        self.assertTrue(
            self.services.update_service_status(
                job_id, 'delivered',
                user_id=self.service_id_user)['success'])
        row = self.db.fetch_one(
            "SELECT status, delivered_at FROM services WHERE id = ?",
            (job_id,))
        self.assertEqual(row['status'], 'delivered')
        self.assertTrue(row['delivered_at'])
        # Terminal: delivered cannot move again.
        self.assertFalse(
            self.services.update_service_status(
                job_id, 'in_progress',
                user_id=self.service_id_user)['success'])
        self.assertFalse(
            self.services.update_service_status(
                job_id, 'cancelled',
                user_id=self.service_id_user)['success'])
        self.assertFalse(
            self.services.update_service_status(
                job_id, 'bogus', user_id=self.service_id_user)['success'])
        self.assertFalse(
            self.services.update_service_status(
                99999, 'done', user_id=self.service_id_user)['success'])

    def test_legacy_status_names_accepted(self):
        job = self._job()
        job_id = job['service_id']
        self.assertTrue(
            self.services.update_service_status(
                job_id, 'in_progress',
                user_id=self.service_id_user)['success'])
        # Old UI sends 'completed' for done.
        self.assertTrue(
            self.services.update_service_status(
                job_id, 'completed', user_id=self.service_id_user)['success'])
        self.assertEqual(self.db.fetch_one(
            "SELECT status FROM services WHERE id = ?", (job_id,))['status'],
            'done')
        # Old filter value 'pending' lists received jobs.
        other = self._job()
        self.assertEqual(len(self.services.get_all_services('pending')), 1)
        self.assertEqual(self.services.get_all_services('pending')[0]['id'],
                         other['service_id'])
        self.assertEqual(len(self.services.get_completed_services()), 1)

    def test_add_part_blocked_when_done(self):
        job = self._job()
        job_id = job['service_id']
        self.services.update_service_status(
            job_id, 'in_progress', user_id=self.service_id_user)
        added = self.services.add_part(
            job_id, 'Cable', 1, 100, user_id=self.service_id_user)
        self.assertTrue(added['success'], added)
        self.assertEqual(self.db.fetch_one(
            "SELECT parts_cost FROM services WHERE id = ?",
            (job_id,))['parts_cost'], 1900)
        self.services.update_service_status(
            job_id, 'done', user_id=self.service_id_user)
        blocked = self.services.add_part(
            job_id, 'Cable', 1, 100, user_id=self.service_id_user)
        self.assertFalse(blocked['success'])
        self.assertEqual(self.db.fetch_one(
            "SELECT parts_cost FROM services WHERE id = ?",
            (job_id,))['parts_cost'], 1900)

    def test_create_rejects_bad_input(self):
        self.assertFalse(self.services.create_service(
            99999, self.product_id, 'Issue',
            user_id=self.service_id_user)['success'])
        self.assertFalse(self.services.create_service(
            self.customer_id, 99999, 'Issue',
            user_id=self.service_id_user)['success'])
        self.assertFalse(self.services.create_service(
            self.customer_id, self.product_id, '  ',
            user_id=self.service_id_user)['success'])
        self.assertFalse(self.services.create_service(
            self.customer_id, self.product_id, 'Issue',
            service_charges=-10, user_id=self.service_id_user)['success'])
        self.assertFalse(self.services.create_service(
            self.customer_id, self.product_id, 'Issue',
            parts=[{'part_name': 'X', 'quantity': 0, 'unit_cost': 5}],
            user_id=self.service_id_user)['success'])
        self.assertEqual(self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM services")['c'], 0)

    def test_assign_moves_received_to_in_progress(self):
        job = self._job()
        result = self.services.assign_service(
            job['service_id'], self.service_id_user,
            user_id=self.service_id_user)
        self.assertTrue(result['success'], result)
        row = self.db.fetch_one(
            "SELECT status, assigned_to FROM services WHERE id = ?",
            (job['service_id'],))
        self.assertEqual((row['status'], row['assigned_to']),
                         ('in_progress', self.service_id_user))

    def test_service_permission_gate(self):
        self.assertFalse(self.services.create_service(
            self.customer_id, self.product_id, 'Issue',
            user_id=self.viewer_id)['success'])
        self.assertFalse(self.services.create_service(
            self.customer_id, self.product_id, 'Issue',
            user_id=self.cashier_id)['success'])


class TestWarranty(TempDbTestCase):
    def test_create_from_sale_uses_product_warranty_days(self):
        sale_id = self._sale_with_product()
        result = self.warranties.create_warranty(
            sale_id, self.product_id, self.customer_id,
            user_id=self.service_id_user)
        self.assertTrue(result['success'], result)
        # Product warranty is 180 days.
        self.assertEqual(result['warranty_days'], 180)
        self.assertEqual(result['warranty_start'], date.today().isoformat())
        self.assertEqual(
            result['warranty_end'],
            (date.today() + timedelta(days=180)).isoformat())
        row = self.db.fetch_one(
            "SELECT * FROM warranties WHERE id = ?",
            (result['warranty_id'],))
        self.assertEqual(row['status'], 'active')
        self.assertTrue(row['warranty_no'].startswith('WAR-'))
        self.assertFalse(self.warranties.is_expired(
            self.warranties.get_warranty(result['warranty_id'])))

    def test_create_with_duration_months_calendar_expiry(self):
        from warranty_module.warranty import _add_months
        sale_id = self._sale_with_product(product_id=self.charger_id)
        result = self.warranties.create_warranty(
            sale_id, self.charger_id, self.customer_id,
            duration_months=12, user_id=self.service_id_user)
        self.assertTrue(result['success'], result)
        self.assertEqual(result['warranty_end'],
                         _add_months(date.today(), 12).isoformat())
        # 31 Jan + 1 month lands on 28/29 Feb, never 31 Feb.
        self.assertEqual(
            _add_months(date(2026, 1, 31), 1), date(2026, 2, 28))

    def test_create_rejects_sale_without_product_and_duplicates(self):
        sale_id = self._sale_with_product()  # sale of Phone only
        self.assertFalse(self.warranties.create_warranty(
            sale_id, self.charger_id, self.customer_id,
            user_id=self.service_id_user)['success'])
        self.assertFalse(self.warranties.create_warranty(
            99999, self.product_id, self.customer_id,
            user_id=self.service_id_user)['success'])
        first = self.warranties.create_warranty(
            sale_id, self.product_id, self.customer_id,
            user_id=self.service_id_user)
        self.assertTrue(first['success'], first)
        self.assertFalse(self.warranties.create_warranty(
            sale_id, self.product_id, self.customer_id,
            user_id=self.service_id_user)['success'])
        self.assertEqual(self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM warranties")['c'], 1)

    def test_claim_on_active_and_resolve_once(self):
        from warranty_module.warranty_claims import (
            create_claim, get_claims, resolve_claim)
        sale_id = self._sale_with_product()
        warranty = self.warranties.create_warranty(
            sale_id, self.product_id, self.customer_id,
            user_id=self.service_id_user)
        claim = create_claim(warranty['warranty_id'], 'Screen flickers',
                             user_id=self.service_id_user, db=self.db)
        self.assertTrue(claim['success'], claim)
        self.assertEqual(get_claims(warranty['warranty_id'], db=self.db)[0]
                         ['claim_status'], 'pending')
        resolved = resolve_claim(claim['claim_id'], 'Repaired',
                                 user_id=self.service_id_user, db=self.db)
        self.assertTrue(resolved['success'], resolved)
        self.assertEqual(resolved['claim_status'], 'resolved')
        again = resolve_claim(claim['claim_id'], 'Repaired again',
                              user_id=self.service_id_user, db=self.db)
        self.assertFalse(again['success'])
        self.assertEqual(get_claims(warranty['warranty_id'], db=self.db)[0]
                         ['resolution'], 'Repaired')

    def test_claim_on_expired_refused_and_marked_expired(self):
        from warranty_module.warranty_claims import create_claim
        sale_id = self._sale_with_product()
        warranty = self.warranties.create_warranty(
            sale_id, self.product_id, self.customer_id,
            warranty_days=365, user_id=self.service_id_user,
            start_date=(date.today() - timedelta(days=400)).isoformat())
        self.assertTrue(warranty['success'], warranty)
        claim = create_claim(warranty['warranty_id'], 'Too late',
                             user_id=self.service_id_user, db=self.db)
        self.assertFalse(claim['success'])
        row = self.db.fetch_one(
            "SELECT status FROM warranties WHERE id = ?",
            (warranty['warranty_id'],))
        self.assertEqual(row['status'], 'expired')
        self.assertEqual(self.db.fetch_one(
            "SELECT COUNT(*) AS c FROM warranty_claims")['c'], 0)

    def test_warranty_permission_gate(self):
        sale_id = self._sale_with_product()
        self.assertFalse(self.warranties.create_warranty(
            sale_id, self.product_id, self.customer_id,
            user_id=self.viewer_id)['success'])
        self.assertFalse(self.warranties.create_warranty(
            sale_id, self.product_id, self.customer_id,
            user_id=self.cashier_id)['success'])


class TestLoyalty(TempDbTestCase):
    def test_earn_on_sale_rule(self):
        result = self.loyalty.earn_on_sale(
            self.customer_id, 250, user_id=self.cashier_id)
        self.assertTrue(result['success'], result)
        self.assertEqual(result['earned'], 2)
        self.assertEqual(result['points'], 2)
        # Under 100 earns nothing and writes no ledger row.
        result = self.loyalty.earn_on_sale(
            self.customer_id, 99, user_id=self.cashier_id)
        self.assertEqual((result['earned'], result['points']), (0, 2))
        self.assertEqual(len(self.loyalty.get_ledger(self.customer_id)), 1)

    def test_earn_redeem_ledger_matches_balance_never_negative(self):
        self.assertEqual(
            self.loyalty.add_points(self.customer_id, 40),
            {'success': True, 'points': 40})
        self.assertFalse(
            self.loyalty.redeem_points(self.customer_id, 41)['success'])
        self.assertEqual(self.loyalty.get_customer_points(self.customer_id),
                         40)
        self.assertEqual(
            self.loyalty.redeem_points(self.customer_id, 40),
            {'success': True, 'points': 0})
        rows = self.loyalty.get_ledger(self.customer_id)
        earn = sum(r['points'] for r in rows
                   if r['transaction_type'] == 'earn')
        redeem = sum(r['points'] for r in rows
                     if r['transaction_type'] == 'redeem')
        self.assertEqual((earn, redeem), (40, 40))
        self.assertEqual(earn - redeem,
                         self.loyalty.get_customer_points(self.customer_id))
        # Invalid amounts never move the balance.
        for bad in (0, -5, 1.5, True, '10'):
            self.assertFalse(
                self.loyalty.add_points(self.customer_id, bad)['success'])
            self.assertFalse(
                self.loyalty.redeem_points(self.customer_id, bad)['success'])
        self.assertEqual(self.loyalty.get_customer_points(self.customer_id), 0)

    def test_loyalty_permission_gate(self):
        self.assertFalse(self.loyalty.earn_on_sale(
            self.customer_id, 500, user_id=self.viewer_id)['success'])
        self.assertFalse(self.loyalty.redeem_points(
            self.customer_id, 1, user_id=self.viewer_id)['success'])
        self.assertEqual(self.loyalty.get_customer_points(self.customer_id), 0)


class TestAuditTrail(TempDbTestCase):
    def test_step5_actions_are_audited(self):
        created = self._quotation(qty=1)
        self.assertTrue(self.quotations.convert_to_sale(
            created['quotation_id'], user_id=self.manager_id)['success'])
        job = self.services.create_service(
            self.customer_id, self.product_id, 'No power',
            user_id=self.service_id_user)
        self.assertTrue(job['success'], job)
        from warranty_module.warranty_claims import create_claim
        sale_id = self._sale_with_product()
        warranty = self.warranties.create_warranty(
            sale_id, self.product_id, self.customer_id,
            user_id=self.service_id_user)
        self.assertTrue(warranty['success'], warranty)
        claim = create_claim(warranty['warranty_id'], 'Dead battery',
                             user_id=self.service_id_user, db=self.db)
        self.assertTrue(claim['success'], claim)
        actions = {r['action'] for r in self.db.fetch_all(
            "SELECT DISTINCT action FROM audit_log")}
        for expected in ('quotation.create', 'quotation.convert',
                         'service.create', 'warranty.create',
                         'warranty.claim'):
            self.assertIn(expected, actions, sorted(actions))


if __name__ == '__main__':
    unittest.main()
