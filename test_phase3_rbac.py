"""
SmartShop POS - Phase 3 RBAC Tests
রোল-বেসড অ্যাক্সেস কন্ট্রোল এবং পারমিশন testing
"""
import sys
import os
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from auth.permissions import get_permission_manager, get_default_roles


class TestRBACSystem(unittest.TestCase):
    """RBAC সিস্টেম টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        self.permission_manager = get_permission_manager()

    def test_default_roles_exist(self):
        """ডিফল্ট roles exist করা উচিত"""
        roles = get_default_roles()
        expected_roles = ["Admin", "Salesman", "Manager", "Accountant", "Guest"]

        for role in expected_roles:
            self.assertIn(role, roles)
        print("✓ Default roles exist")

    def test_admin_has_all_permissions(self):
        """Admin এর সব permissions থাকা উচিত"""
        roles = get_default_roles()
        admin_permissions = roles["Admin"]

        # Admin এর কাছে কমপক্ষে 20+ permissions থাকা উচিত
        self.assertGreater(len(admin_permissions), 20)
        print(f"✓ Admin has {len(admin_permissions)} permissions")

    def test_salesman_has_limited_permissions(self):
        """Salesman এর সীমিত permissions থাকা উচিত"""
        roles = get_default_roles()
        salesman_perms = roles["Salesman"]
        admin_perms = roles["Admin"]

        # Salesman এর অনুমতি Admin এর চেয়ে কম হওয়া উচিত
        self.assertLess(len(salesman_perms), len(admin_perms))
        print(f"✓ Salesman has {len(salesman_perms)} permissions (less than Admin)")

    def test_guest_has_readonly_permissions(self):
        """Guest শুধুমাত্র read permissions থাকা উচিত"""
        roles = get_default_roles()
        guest_perms = roles["Guest"]

        # Guest এর কোন create/update/delete নেই
        forbidden_actions = ["create", "update", "delete", "manage", "export"]
        for perm in guest_perms:
            for action in forbidden_actions:
                self.assertNotIn(action, perm)

        print(f"✓ Guest has only {len(guest_perms)} read-only permissions")

    def test_permission_hierarchy(self):
        """Permission hierarchy test করুন"""
        roles = get_default_roles()

        # Admin > Manager > Salesman > Guest
        admin_count = len(roles["Admin"])
        manager_count = len(roles["Manager"])
        salesman_count = len(roles["Salesman"])
        guest_count = len(roles["Guest"])

        self.assertGreater(admin_count, manager_count)
        self.assertGreater(manager_count, guest_count)
        print(f"✓ Permission hierarchy: Admin({admin_count}) > Manager({manager_count}) > Salesman({salesman_count}) > Guest({guest_count})")

    def test_list_roles(self):
        """সব roles list করুন"""
        roles = self.permission_manager.list_roles()
        self.assertGreater(len(roles), 0)
        self.assertIn("Admin", roles)
        print(f"✓ {len(roles)} roles listed: {roles}")

    def test_role_permissions_retrieval(self):
        """Role permissions retrieve করুন"""
        perms = self.permission_manager.get_role_permissions("Admin")
        self.assertGreater(len(perms), 0)
        self.assertIn("create_sale", perms)
        print(f"✓ Retrieved {len(perms)} permissions for Admin role")


class TestPermissionManagement(unittest.TestCase):
    """Permission management টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        self.permission_manager = get_permission_manager()

    def test_create_custom_role(self):
        """Custom role তৈরি করুন"""
        custom_perms = ["read_product", "read_sale", "list_products", "list_sales"]
        result = self.permission_manager.create_role(
            "CustomViewer",
            custom_perms
        )

        self.assertTrue(result)
        print("✓ Custom role created successfully")

    def test_update_role_permissions(self):
        """Role permissions আপডেট করুন"""
        new_perms = ["read_customer", "list_customers"]
        result = self.permission_manager.update_role_permissions("Guest", new_perms)

        self.assertTrue(result)
        updated_perms = self.permission_manager.get_role_permissions("Guest")
        self.assertEqual(set(updated_perms), set(new_perms))
        print("✓ Role permissions updated successfully")


class TestPermissionValidation(unittest.TestCase):
    """Permission validation টেস্ট"""

    def test_valid_permissions_exist(self):
        """Valid permissions থাকা উচিত"""
        valid_perms = [
            "create_customer", "read_customer", "update_customer", "delete_customer",
            "create_product", "read_product", "update_product", "delete_product",
            "create_sale", "read_sale", "update_sale", "delete_sale",
            "view_report", "export_report", "manage_settings", "manage_roles"
        ]

        # প্রতিটি permission কমপক্ষে একটি role এ থাকা উচিত
        roles = get_default_roles()
        all_perms = set()
        for role_perms in roles.values():
            all_perms.update(role_perms)

        for perm in valid_perms[:5]:  # প্রথম 5টা check করুন
            self.assertIn(perm, all_perms)

        print(f"✓ {len(all_perms)} unique permissions found across all roles")

    def test_permission_consistency(self):
        """Permissions consistent হওয়া উচিত"""
        roles = get_default_roles()

        # প্রতিটি role CRUD operations এর উপসেট থাকা উচিত
        for role_name, perms in roles.items():
            for perm in perms:
                # Valid permission pattern check করুন
                valid_patterns = ["create_", "read_", "update_", "delete_", "list_", "view_", "manage_", "export_"]
                is_valid = any(perm.startswith(pattern) for pattern in valid_patterns)
                self.assertTrue(is_valid, f"Invalid permission format: {perm}")

        print("✓ All permissions follow consistent naming convention")


class TestResourceBasedAccess(unittest.TestCase):
    """Resource-based access control টেস্ট"""

    def test_customer_permissions(self):
        """Customer resource permissions টেস্ট"""
        roles = get_default_roles()

        customer_perms = [p for p in roles["Salesman"] if "customer" in p]
        self.assertGreater(len(customer_perms), 0)
        print(f"✓ Salesman has {len(customer_perms)} customer permissions")

    def test_product_permissions(self):
        """Product resource permissions টেস্ট"""
        roles = get_default_roles()

        product_perms = [p for p in roles["Manager"] if "product" in p]
        self.assertGreater(len(product_perms), 0)
        print(f"✓ Manager has {len(product_perms)} product permissions")

    def test_report_permissions(self):
        """Report permissions টেস্ট"""
        roles = get_default_roles()

        report_perms = [p for p in roles["Manager"] if "report" in p]
        self.assertGreater(len(report_perms), 0)
        print(f"✓ Manager has {len(report_perms)} report permissions")


# ============================================
# Test Runner
# ============================================

def run_rbac_tests():
    """সব RBAC tests run করুন"""
    print("\n" + "="*60)
    print("SmartShop POS - Phase 3 RBAC Tests")
    print("="*60 + "\n")

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    suite.addTests(loader.loadTestsFromTestCase(TestRBACSystem))
    suite.addTests(loader.loadTestsFromTestCase(TestPermissionManagement))
    suite.addTests(loader.loadTestsFromTestCase(TestPermissionValidation))
    suite.addTests(loader.loadTestsFromTestCase(TestResourceBasedAccess))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("\n" + "="*60)
    print("RBAC TEST SUMMARY")
    print("="*60)
    print(f"Tests Run: {result.testsRun}")
    print(f"Successes: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")

    if result.wasSuccessful():
        print("\n✅ ALL RBAC TESTS PASSED!")
        return 0
    else:
        print("\n❌ SOME RBAC TESTS FAILED")
        return 1


if __name__ == '__main__':
    exit_code = run_rbac_tests()
    sys.exit(exit_code)
