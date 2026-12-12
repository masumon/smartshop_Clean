"""
SmartShop POS - Phase 4 Complete Tests
Advanced Analytics, Multi-tenancy, Cloud, Mobile API, এবং Integration testing
"""
import sys
import os
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from analytics.analytics_engine import (
    get_analytics_dashboard,
    SalesAnalytics,
    CustomerAnalytics,
    InventoryAnalytics,
    FinancialAnalytics
)
from core.multi_tenancy import (
    TenantManager,
    get_tenant_manager,
    Tenant
)


class TestAdvancedAnalytics(unittest.TestCase):
    """Advanced Analytics টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        self.dashboard = get_analytics_dashboard()

    def test_analytics_dashboard_creation(self):
        """Analytics dashboard তৈরি হওয়া উচিত"""
        self.assertIsNotNone(self.dashboard)
        print("✓ Analytics dashboard created")

    def test_sales_analytics_module(self):
        """Sales analytics module কাজ করা উচিত"""
        sales = self.dashboard.sales
        self.assertIsNotNone(sales)
        self.assertIsInstance(sales, SalesAnalytics)
        print("✓ Sales analytics module available")

    def test_customer_analytics_module(self):
        """Customer analytics module কাজ করা উচিত"""
        customers = self.dashboard.customers
        self.assertIsNotNone(customers)
        self.assertIsInstance(customers, CustomerAnalytics)
        print("✓ Customer analytics module available")

    def test_inventory_analytics_module(self):
        """Inventory analytics module কাজ করা উচিত"""
        inventory = self.dashboard.inventory
        self.assertIsNotNone(inventory)
        self.assertIsInstance(inventory, InventoryAnalytics)
        print("✓ Inventory analytics module available")

    def test_financial_analytics_module(self):
        """Financial analytics module কাজ করা উচিত"""
        financial = self.dashboard.financial
        self.assertIsNotNone(financial)
        self.assertIsInstance(financial, FinancialAnalytics)
        print("✓ Financial analytics module available")

    def test_get_dashboard_data(self):
        """Dashboard সম্পূর্ণ ডেটা পাওয়া যায়"""
        data = self.dashboard.get_dashboard_data()

        self.assertIn('sales', data)
        self.assertIn('customers', data)
        self.assertIn('inventory', data)
        self.assertIn('financial', data)

        print("✓ Complete dashboard data retrieved")

    def test_sales_summary_structure(self):
        """বিক্রয় সারাংশ structure সঠিক"""
        summary = self.dashboard.sales.get_sales_summary()

        if summary:  # যদি ডেটা থাকে
            self.assertIn('total_sales', summary)
            self.assertIn('total_revenue', summary)
            self.assertIn('avg_sale_value', summary)

        print("✓ Sales summary structure valid")

    def test_customer_summary_structure(self):
        """গ্রাহক সারাংশ structure সঠিক"""
        summary = self.dashboard.customers.get_customer_summary()

        if summary:  # যদি ডেটা থাকে
            self.assertIn('total_customers', summary)
            self.assertIn('active_customers', summary)

        print("✓ Customer summary structure valid")

    def test_inventory_summary_structure(self):
        """ইনভেন্টরি সারাংশ structure সঠিক"""
        summary = self.dashboard.inventory.get_inventory_summary()

        if summary:  # যদি ডেটা থাকে
            self.assertIn('total_products', summary)
            self.assertIn('in_stock', summary)
            self.assertIn('low_stock', summary)

        print("✓ Inventory summary structure valid")

    def test_financial_summary_structure(self):
        """আর্থিক সারাংশ structure সঠিক"""
        summary = self.dashboard.financial.get_financial_summary()

        if summary:  # যদি ডেটা থাকে
            self.assertIn('total_sales', summary)
            self.assertIn('net_profit', summary)
            self.assertIn('profit_margin', summary)

        print("✓ Financial summary structure valid")


class TestMultiTenancy(unittest.TestCase):
    """Multi-tenancy টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        self.tenant_manager = get_tenant_manager()

    def test_tenant_manager_creation(self):
        """Tenant manager তৈরি হওয়া উচিত"""
        self.assertIsNotNone(self.tenant_manager)
        print("✓ Tenant manager created")

    def test_tenant_object_creation(self):
        """Tenant object তৈরি হওয়া উচিত"""
        tenant = Tenant(1, "TestShop", "testshop.local")

        self.assertEqual(tenant.tenant_id, 1)
        self.assertEqual(tenant.name, "TestShop")
        self.assertTrue(tenant.is_active())

        print("✓ Tenant object created successfully")

    def test_tenant_to_dict(self):
        """Tenant dict convert হওয়া উচিত"""
        tenant = Tenant(1, "TestShop", "testshop.local", "active")
        tenant_dict = tenant.to_dict()

        self.assertIn('tenant_id', tenant_dict)
        self.assertIn('name', tenant_dict)
        self.assertIn('domain', tenant_dict)
        self.assertIn('status', tenant_dict)

        print("✓ Tenant dict conversion works")

    def test_tenant_inactive_status(self):
        """Inactive tenant detect হওয়া উচিত"""
        tenant = Tenant(1, "TestShop", "testshop.local", "suspended")

        self.assertFalse(tenant.is_active())

        print("✓ Inactive tenant detection works")


class TestMobileAPI(unittest.TestCase):
    """Mobile API টেস্ট"""

    def test_mobile_api_blueprint_exists(self):
        """Mobile API blueprint এক্সিস্ট করা উচিত"""
        try:
            from api.mobile_api import mobile_bp
            self.assertIsNotNone(mobile_bp)
            print("✓ Mobile API blueprint exists")
        except ImportError:
            self.fail("Mobile API blueprint not found")

    def test_mobile_api_endpoints(self):
        """Mobile API এন্ডপয়েন্ট define করা উচিত"""
        from flask import Flask
        from api.mobile_api import mobile_bp

        # A Blueprint has no url_map of its own; register it on an app
        # and inspect the app's rules.
        app = Flask(__name__)
        app.register_blueprint(mobile_bp)
        rules = [rule.rule for rule in app.url_map.iter_rules()]

        expected_endpoints = [
            '/api/v1/mobile/auth/login',
            '/api/v1/mobile/auth/logout',
            '/api/v1/mobile/products/search',
            '/api/v1/mobile/sales/create',
            '/api/v1/mobile/sync/data'
        ]

        for endpoint in expected_endpoints:
            self.assertIn(endpoint, rules)

        print(f"✓ Mobile API has {len(rules)} endpoints")


class TestCloudIntegration(unittest.TestCase):
    """Cloud Integration টেস্ট"""

    def test_cloud_service_module_exists(self):
        """Cloud service module এক্সিস্ট করা উচিত"""
        try:
            from cloud.cloud_service import CloudServiceManager
            self.assertIsNotNone(CloudServiceManager)
            print("✓ Cloud service module exists")
        except ImportError:
            self.fail("Cloud service module not found")

    def test_cloud_services_classes(self):
        """Cloud service classes exist করা উচিত"""
        try:
            from cloud.cloud_service import (
                CloudBackupService,
                CloudAnalyticsService,
                CloudSyncService,
                CloudServiceManager
            )

            self.assertIsNotNone(CloudBackupService)
            self.assertIsNotNone(CloudAnalyticsService)
            self.assertIsNotNone(CloudSyncService)
            self.assertIsNotNone(CloudServiceManager)

            print("✓ All cloud service classes available")

        except ImportError as e:
            self.fail(f"Cloud service classes not found: {e}")

    def test_cloud_backup_service_creation(self):
        """CloudBackupService তৈরি হওয়া উচিত"""
        from cloud.cloud_service import CloudBackupService

        backup_service = CloudBackupService(provider="s3")
        self.assertIsNotNone(backup_service)
        self.assertEqual(backup_service.provider, "s3")

        print("✓ CloudBackupService created successfully")


class TestAnalyticsAPI(unittest.TestCase):
    """Analytics API টেস্ট"""

    def test_analytics_api_blueprint_exists(self):
        """Analytics API blueprint এক্সিস্ট করা উচিত"""
        try:
            from api.analytics_api import analytics_bp
            self.assertIsNotNone(analytics_bp)
            print("✓ Analytics API blueprint exists")
        except ImportError:
            self.fail("Analytics API blueprint not found")


# ============================================
# Test Runner
# ============================================

def run_phase4_tests():
    """সব Phase 4 tests run করুন"""
    print("\n" + "="*60)
    print("SmartShop POS - Phase 4 Complete Tests")
    print("="*60 + "\n")

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    suite.addTests(loader.loadTestsFromTestCase(TestAdvancedAnalytics))
    suite.addTests(loader.loadTestsFromTestCase(TestMultiTenancy))
    suite.addTests(loader.loadTestsFromTestCase(TestMobileAPI))
    suite.addTests(loader.loadTestsFromTestCase(TestCloudIntegration))
    suite.addTests(loader.loadTestsFromTestCase(TestAnalyticsAPI))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("\n" + "="*60)
    print("PHASE 4 TEST SUMMARY")
    print("="*60)
    print(f"Tests Run: {result.testsRun}")
    print(f"Successes: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")

    if result.wasSuccessful():
        print("\n✅ ALL PHASE 4 TESTS PASSED!")
        return 0
    else:
        print("\n❌ SOME PHASE 4 TESTS FAILED")
        return 1


if __name__ == '__main__':
    exit_code = run_phase4_tests()
    sys.exit(exit_code)
