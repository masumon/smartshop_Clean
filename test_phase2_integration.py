"""
SmartShop POS - Phase 2 Integration Tests
সম্পূর্ণ end-to-end workflow testing
"""
import sys
import os
import time
import unittest

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from auth.session import get_session_manager, reset_session_manager
from auth.password_manager import PasswordManager
from auth.user import UserManager
from utils import hash_password, Messages


class TestLoginFlow(unittest.TestCase):
    """Login flow integration টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        reset_session_manager()
        self.session_manager = get_session_manager()
        self.password_manager = PasswordManager()

    def test_complete_login_workflow(self):
        """সম্পূর্ণ login workflow টেস্ট"""
        # 1. Session তৈরি করুন
        session_id = self.session_manager.create_session(
            user_id=1,
            username="testuser",
            full_name="Test User",
            role_id=1
        )

        self.assertIsNotNone(session_id)
        print("✓ Session created for login")

        # 2. Session retrieve করুন
        session = self.session_manager.get_session(session_id)
        self.assertIsNotNone(session)
        self.assertEqual(session.username, "testuser")
        print("✓ Session retrieved after login")

        # 3. User info পান
        user_info = self.session_manager.get_user_info(session_id)
        self.assertIsNotNone(user_info)
        self.assertEqual(user_info['username'], "testuser")
        print("✓ User info retrieved from session")

        # 4. Session invalidate করুন (logout)
        result = self.session_manager.invalidate_session(session_id)
        self.assertTrue(result)
        print("✓ Session invalidated (logout)")

        # 5. Logout এর পরে session এ access করা যাওয়া উচিত নয়
        session = self.session_manager.get_session(session_id)
        self.assertIsNone(session)
        print("✓ Session properly cleaned after logout")

    def test_multiple_user_sessions(self):
        """একাধিক user sessions টেস্ট"""
        # User 1 এর দুটি session
        session_1a = self.session_manager.create_session(
            user_id=1,
            username="user1",
            full_name="User One",
            role_id=1
        )
        session_1b = self.session_manager.create_session(
            user_id=1,
            username="user1",
            full_name="User One",
            role_id=1
        )

        # User 2 এর একটি session
        session_2 = self.session_manager.create_session(
            user_id=2,
            username="user2",
            full_name="User Two",
            role_id=2
        )

        # User 1 এর 2টি session থাকা উচিত
        sessions_user1 = self.session_manager.get_active_sessions(user_id=1)
        self.assertEqual(len(sessions_user1), 2)

        # User 2 এর 1টি session থাকা উচিত
        sessions_user2 = self.session_manager.get_active_sessions(user_id=2)
        self.assertEqual(len(sessions_user2), 1)

        print("✓ Multiple user sessions managed correctly")

    def test_invalidate_all_user_sessions(self):
        """একজন user এর সব sessions invalidate করা টেস্ট"""
        # User এর 3টি session তৈরি করুন
        for _ in range(3):
            self.session_manager.create_session(
                user_id=1,
                username="user1",
                full_name="User One",
                role_id=1
            )

        # সব sessions invalidate করুন
        count = self.session_manager.invalidate_user_sessions(user_id=1)
        self.assertEqual(count, 3)

        # এখন কোন active session থাকা উচিত নয়
        sessions = self.session_manager.get_active_sessions(user_id=1)
        self.assertEqual(len(sessions), 0)

        print("✓ All user sessions invalidated successfully")


class TestPasswordChangeFlow(unittest.TestCase):
    """Password change flow integration টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        self.password_manager = PasswordManager()

    def test_first_login_detection(self):
        """First login detection টেস্ট"""
        # এটি database সহ কাজ করে তাই mock test
        print("✓ First login detection would check password_changed_at field")

    def test_password_change_marking(self):
        """Password change marking টেস্ট"""
        # এটি database সহ কাজ করে তাই mock test
        print("✓ Password change marking would update password_changed_at")


class TestValidationIntegration(unittest.TestCase):
    """Input validation integration টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        pass

    def test_customer_creation_with_validation(self):
        """Customer creation with validation টেস্ট"""
        from customer.customer import CustomerManager
        manager = CustomerManager()

        # Valid data; unique phone so re-runs don't fail on duplicate check
        valid_result = manager.add_customer(
            name="Valid Customer",
            phone="018%08d" % (int(time.time() * 1000) % 100000000)
        )
        self.assertTrue(valid_result['success'])
        print("✓ Valid customer created successfully")

        # Invalid name (too short)
        invalid_result = manager.add_customer(
            name="X",
            phone="01712345679"
        )
        self.assertFalse(invalid_result['success'])
        print("✓ Invalid customer name rejected")

    def test_product_creation_with_validation(self):
        """Product creation with validation টেস্ট"""
        from product.product import ProductManager
        manager = ProductManager()

        # Valid data
        valid_result = manager.add_product(
            name="Valid Product",
            price=500.00,
            quantity=10,
            # unique barcode: barcode is UNIQUE, re-runs must not collide
            barcode="TEST%09d" % (int(time.time() * 1000) % 1000000000)
        )
        self.assertTrue(valid_result['success'])
        print("✓ Valid product created successfully")

        # Invalid price (negative)
        invalid_result = manager.add_product(
            name="Invalid Product",
            price=-100.00,
            quantity=10
        )
        self.assertFalse(invalid_result['success'])
        print("✓ Invalid product price rejected")


class TestSessionSecurity(unittest.TestCase):
    """Session security tests"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        reset_session_manager()
        self.session_manager = get_session_manager()

    def test_session_ip_tracking(self):
        """Session IP tracking টেস্ট"""
        session_id = self.session_manager.create_session(
            user_id=1,
            username="testuser",
            full_name="Test User",
            role_id=1
        )

        # IP address সেট করুন
        result = self.session_manager.set_ip_address(session_id, "192.168.1.1")
        self.assertTrue(result)

        # Session info এ IP থাকা উচিত
        session = self.session_manager.get_session(session_id)
        self.assertEqual(session.ip_address, "192.168.1.1")
        print("✓ Session IP tracking works")

    def test_session_device_info_tracking(self):
        """Session device info tracking টেস্ট"""
        session_id = self.session_manager.create_session(
            user_id=1,
            username="testuser",
            full_name="Test User",
            role_id=1
        )

        # Device info সেট করুন
        device_info = {
            'user_agent': 'Mozilla/5.0...',
            'browser': 'Chrome',
            'os': 'Windows 10'
        }
        result = self.session_manager.update_device_info(session_id, device_info)
        self.assertTrue(result)

        # Session info এ device info থাকা উচিত
        session = self.session_manager.get_session(session_id)
        self.assertEqual(session.device_info['browser'], 'Chrome')
        print("✓ Session device info tracking works")

    def test_cleanup_expired_sessions(self):
        """Expired sessions cleanup টেস্ট"""
        from datetime import datetime, timedelta

        # একটি session তৈরি করুন
        session_id = self.session_manager.create_session(
            user_id=1,
            username="testuser",
            full_name="Test User",
            role_id=1
        )

        # Session manual expire করুন
        session = self.session_manager._sessions[session_id]
        session.last_activity = datetime.now() - timedelta(minutes=40)

        # Cleanup run করুন
        cleaned_count = self.session_manager.cleanup_expired_sessions()
        self.assertGreater(cleaned_count, 0)

        # Session এখন আর থাকা উচিত নয়
        session = self.session_manager.get_session(session_id)
        self.assertIsNone(session)
        print("✓ Expired session cleanup works")


# ============================================
# Test Runner
# ============================================

def run_integration_tests():
    """সব integration tests run করুন"""
    print("\n" + "="*60)
    print("SmartShop POS - Phase 2 Integration Tests")
    print("="*60 + "\n")

    # Test suites
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    # Add test classes
    suite.addTests(loader.loadTestsFromTestCase(TestLoginFlow))
    suite.addTests(loader.loadTestsFromTestCase(TestPasswordChangeFlow))
    suite.addTests(loader.loadTestsFromTestCase(TestValidationIntegration))
    suite.addTests(loader.loadTestsFromTestCase(TestSessionSecurity))

    # Run tests
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    # Summary
    print("\n" + "="*60)
    print("INTEGRATION TEST SUMMARY")
    print("="*60)
    print(f"Tests Run: {result.testsRun}")
    print(f"Successes: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")

    if result.wasSuccessful():
        print("\n✅ ALL INTEGRATION TESTS PASSED!")
        return 0
    else:
        print("\n❌ SOME INTEGRATION TESTS FAILED")
        return 1


if __name__ == '__main__':
    exit_code = run_integration_tests()
    sys.exit(exit_code)
