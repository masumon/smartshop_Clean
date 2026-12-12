"""
SmartShop POS - Phase 2 Security Tests
CSRF, Session, Password Management এবং Input Validation testing
"""
import sys
import os
import time
import unittest
from datetime import datetime, timedelta

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import modules to test
from api.middleware import CSRFProtection, csrf_protection, require_auth
from auth.session import Session, SessionManager, get_session_manager, reset_session_manager
from auth.password_manager import PasswordManager, get_password_manager
from utils import hash_password, verify_password
from customer.customer import CustomerManager, get_customer_manager
from product.product import ProductManager, get_product_manager


class TestCSRFProtection(unittest.TestCase):
    """CSRF প্রোটেকশন টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        pass

    def test_csrf_token_generation(self):
        """CSRF token generation টেস্ট করুন"""
        token = CSRFProtection.generate_token()
        self.assertIsNotNone(token)
        self.assertGreater(len(token), 20)
        print("✓ CSRF token generation works")

    def test_csrf_token_validation(self):
        """CSRF token validation টেস্ট করুন"""
        session_id = "test_session_123"
        token = CSRFProtection.generate_token(session_id)

        # সঠিক token দিয়ে validation
        self.assertTrue(CSRFProtection.validate_token(token, session_id))
        print("✓ CSRF token validation works")

    def test_csrf_token_validation_fails_with_wrong_token(self):
        """ভুল token দিয়ে validation fail হওয়া উচিত"""
        session_id = "test_session_123"
        token = CSRFProtection.generate_token(session_id)
        wrong_token = "wrong_token_12345"

        # ভুল token দিয়ে validation ব্যর্থ হওয়া উচিত
        self.assertFalse(CSRFProtection.validate_token(wrong_token, session_id))
        print("✓ CSRF token validation correctly rejects invalid tokens")

    def test_csrf_token_validation_fails_without_session(self):
        """Session ছাড়া token validation fail হওয়া উচিত"""
        token = CSRFProtection.generate_token()
        self.assertFalse(CSRFProtection.validate_token(token, None))
        print("✓ CSRF token validation correctly rejects tokens without session")


class TestSessionManagement(unittest.TestCase):
    """Session ম্যানেজমেন্ট টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        reset_session_manager()
        self.session_manager = get_session_manager()

    def test_session_creation(self):
        """নতুন session তৈরি টেস্ট"""
        session_id = self.session_manager.create_session(
            user_id=1,
            username="testuser",
            full_name="Test User",
            role_id=1
        )
        self.assertIsNotNone(session_id)
        self.assertGreater(len(session_id), 20)
        print("✓ Session creation works")

    def test_session_retrieval(self):
        """Session retrieve টেস্ট"""
        session_id = self.session_manager.create_session(
            user_id=1,
            username="testuser",
            full_name="Test User",
            role_id=1
        )

        session = self.session_manager.get_session(session_id)
        self.assertIsNotNone(session)
        self.assertEqual(session.user_id, 1)
        self.assertEqual(session.username, "testuser")
        print("✓ Session retrieval works")

    def test_session_expiration(self):
        """Session expiration টেস্ট"""
        session_id = self.session_manager.create_session(
            user_id=1,
            username="testuser",
            full_name="Test User",
            role_id=1
        )

        session = self.session_manager.get_session(session_id)
        # Manually set last_activity to old time
        session.last_activity = datetime.now() - timedelta(minutes=40)

        # এখন session expired হওয়া উচিত
        self.assertTrue(session.is_expired())
        print("✓ Session expiration detection works")

    def test_session_invalidation(self):
        """Session invalidation টেস্ট"""
        session_id = self.session_manager.create_session(
            user_id=1,
            username="testuser",
            full_name="Test User",
            role_id=1
        )

        # Session invalidate করুন
        result = self.session_manager.invalidate_session(session_id)
        self.assertTrue(result)

        # এখন session None হওয়া উচিত
        session = self.session_manager.get_session(session_id)
        self.assertIsNone(session)
        print("✓ Session invalidation works")

    def test_multiple_sessions_per_user(self):
        """একজন user এর জন্য একাধিক session টেস্ট"""
        session_id1 = self.session_manager.create_session(
            user_id=1,
            username="testuser",
            full_name="Test User",
            role_id=1
        )
        session_id2 = self.session_manager.create_session(
            user_id=1,
            username="testuser",
            full_name="Test User",
            role_id=1
        )

        # দুটি ভিন্ন session হওয়া উচিত
        self.assertNotEqual(session_id1, session_id2)

        # দুটি session উভয়ই active থাকা উচিত
        sessions = self.session_manager.get_active_sessions(user_id=1)
        self.assertEqual(len(sessions), 2)
        print("✓ Multiple sessions per user works")


class TestPasswordManagement(unittest.TestCase):
    """Password ম্যানেজমেন্ট টেস্ট (Mock testing)"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        self.password_manager = PasswordManager()

    def test_password_hashing(self):
        """পাসওয়ার্ড hashing টেস্ট"""
        password = "TestPassword@123"
        hashed = hash_password(password)

        # Hashed password original এর সাথে মিলবে না
        self.assertNotEqual(password, hashed)
        # Hashed password bcrypt format হওয়া উচিত ($2b$ prefix)
        self.assertTrue(hashed.startswith('$2b$'))
        print("✓ Password hashing works (bcrypt)")

    def test_password_verification(self):
        """পাসওয়ার্ড verification টেস্ট"""
        password = "TestPassword@123"
        hashed = hash_password(password)

        # সঠিক password দিয়ে verify হওয়া উচিত
        self.assertTrue(verify_password(password, hashed))
        print("✓ Password verification works")

    def test_password_verification_fails_with_wrong_password(self):
        """ভুল password দিয়ে verification fail হওয়া উচিত"""
        password = "TestPassword@123"
        wrong_password = "WrongPassword@456"
        hashed = hash_password(password)

        # ভুল password দিয়ে verify ব্যর্থ হওয়া উচিত
        self.assertFalse(verify_password(wrong_password, hashed))
        print("✓ Password verification correctly rejects wrong passwords")


class TestInputValidation(unittest.TestCase):
    """Input Validation টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        pass

    def test_customer_validation(self):
        """Customer input validation টেস্ট"""
        # Valid customer data; unique phone so re-runs / other suites that
        # already inserted a fixed number don't fail on the duplicate check
        customer_data = {
            'name': 'John Doe',
            'phone': '017%08d' % (int(time.time() * 1000) % 100000000),
            'email': 'john@example.com'
        }

        # Mock customer manager
        from customer.customer import CustomerManager
        manager = CustomerManager()

        # Add customer (validation happens inside)
        result = manager.add_customer(**customer_data)
        self.assertTrue(result['success'])
        print("✓ Customer validation works")

    def test_product_validation(self):
        """Product input validation টেস্ট"""
        # Valid product data
        product_data = {
            'name': 'Test Product',
            'price': 500.00,
            'quantity': 10,
            # unique barcode: barcode is UNIQUE, re-runs must not collide
            'barcode': 'TEST%09d' % (int(time.time() * 1000) % 1000000000),
        }

        # Mock product manager
        from product.product import ProductManager
        manager = ProductManager()

        # Add product (validation happens inside)
        result = manager.add_product(**product_data)
        self.assertTrue(result['success'])
        print("✓ Product validation works")

    def test_invalid_customer_name(self):
        """Invalid customer name টেস্ট"""
        # Too short name
        customer_data = {
            'name': 'A',  # এক অক্ষর - invalid
            'phone': '01712345678'
        }

        from customer.customer import CustomerManager
        manager = CustomerManager()

        result = manager.add_customer(**customer_data)
        self.assertFalse(result['success'])
        print("✓ Invalid customer name correctly rejected")

    def test_invalid_product_name(self):
        """Invalid product name টেস্ট"""
        # Too short name
        product_data = {
            'name': 'P',  # এক অক্ষর - invalid
            'price': 500.00,
            'quantity': 10
        }

        from product.product import ProductManager
        manager = ProductManager()

        result = manager.add_product(**product_data)
        self.assertFalse(result['success'])
        print("✓ Invalid product name correctly rejected")


class TestDashboardConsolidation(unittest.TestCase):
    """Dashboard consolidation টেস্ট"""

    def test_base_dashboard_import(self):
        """BaseDashboard import টেস্ট"""
        try:
            from ui.ui_base_dashboard import BaseDashboard
            self.assertIsNotNone(BaseDashboard)
            print("✓ BaseDashboard imports successfully")
        except ImportError as e:
            self.fail(f"BaseDashboard import failed: {e}")

    def test_professional_dashboard_import(self):
        """Professional Dashboard import টেস্ট"""
        try:
            from ui.ui_professional_dashboard_v2 import ProfessionalDashboard
            self.assertIsNotNone(ProfessionalDashboard)
            print("✓ ProfessionalDashboard imports successfully")
        except ImportError as e:
            self.fail(f"ProfessionalDashboard import failed: {e}")

    def test_analytics_dashboard_import(self):
        """Analytics Dashboard import টেস্ট"""
        try:
            from ui.ui_analytics_dashboard_v2 import ProfessionalAnalyticsDashboard
            self.assertIsNotNone(ProfessionalAnalyticsDashboard)
            print("✓ ProfessionalAnalyticsDashboard imports successfully")
        except ImportError as e:
            self.fail(f"ProfessionalAnalyticsDashboard import failed: {e}")


class TestDIContainer(unittest.TestCase):
    """DI Container টেস্ট"""

    def test_container_import(self):
        """DI Container import টেস্ট"""
        try:
            from core.di_container import get_container, setup_container
            self.assertIsNotNone(get_container)
            self.assertIsNotNone(setup_container)
            print("✓ DI Container imports successfully")
        except ImportError as e:
            self.fail(f"DI Container import failed: {e}")

    def test_container_initialization(self):
        """Container initialization টেস্ট"""
        try:
            from core.di_container import get_container, reset_container
            reset_container()
            container = get_container()
            self.assertIsNotNone(container)
            print("✓ DI Container initialization works")
        except Exception as e:
            self.fail(f"Container initialization failed: {e}")


# ============================================
# Test Runner
# ============================================

def run_tests():
    """সব tests run করুন"""
    print("\n" + "="*60)
    print("SmartShop POS - Phase 2 Security Tests")
    print("="*60 + "\n")

    # Test suites
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # Add test classes
    suite.addTests(loader.loadTestsFromTestCase(TestCSRFProtection))
    suite.addTests(loader.loadTestsFromTestCase(TestSessionManagement))
    suite.addTests(loader.loadTestsFromTestCase(TestPasswordManagement))
    suite.addTests(loader.loadTestsFromTestCase(TestInputValidation))
    suite.addTests(loader.loadTestsFromTestCase(TestDashboardConsolidation))
    suite.addTests(loader.loadTestsFromTestCase(TestDIContainer))

    # Run tests
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    print(f"Tests Run: {result.testsRun}")
    print(f"Successes: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")

    if result.wasSuccessful():
        print("\n✅ ALL TESTS PASSED!")
        return 0
    else:
        print("\n❌ SOME TESTS FAILED")
        return 1


if __name__ == '__main__':
    exit_code = run_tests()
    sys.exit(exit_code)
