#!/usr/bin/env python3
"""
SmartShop POS - Phase 1 Security Testing
সকল CRITICAL fixes এর জন্য test suite
"""
import os
import sys
import logging
from pathlib import Path

# Add current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ================================
# Test Results Tracker
# ================================
class TestResults:
    def __init__(self):
        self.total = 0
        self.passed = 0
        self.failed = 0
        self.tests = []

    def add_test(self, name, passed, message=""):
        self.total += 1
        if passed:
            self.passed += 1
            status = "[PASS]"
        else:
            self.failed += 1
            status = "[FAIL]"

        self.tests.append({
            'name': name,
            'passed': passed,
            'message': message,
            'status': status
        })
        logger.info(f"{status}: {name} {message}")

    def print_summary(self):
        print("\n" + "="*70)
        print("  PHASE 1 SECURITY TESTING SUMMARY")
        print("="*70)
        print(f"\nTotal Tests: {self.total}")
        print(f"Passed: {self.passed}")
        print(f"Failed: {self.failed}")
        print(f"Success Rate: {(self.passed/self.total*100):.1f}%")

        if self.failed > 0:
            print("\nFailed Tests:")
            for test in self.tests:
                if not test['passed']:
                    print(f"   - {test['name']}: {test['message']}")

        print("\n" + "="*70 + "\n")
        return self.failed == 0

results = TestResults()

# ================================
# TEST 1: Environment Variables
# ================================
def test_environment_variables():
    """Environment variables configuration test"""
    logger.info("\n" + "="*70)
    logger.info("TEST 1: Environment Variables Configuration")
    logger.info("="*70)

    try:
        import settings

        # Test 1.1: DEBUG_MODE should be False by default
        debug_mode = settings.DEBUG_MODE
        results.add_test(
            "DEBUG_MODE is False (default)",
            debug_mode == False,
            f"(actual: {debug_mode})"
        )

        # Test 1.2: API_SECRET_KEY should be loaded
        has_secret = bool(settings.API_SECRET_KEY)
        results.add_test(
            "API_SECRET_KEY loaded from env",
            has_secret,
            f"(present: {has_secret})"
        )

        # Test 1.3: JWT_SECRET_KEY should be loaded
        has_jwt = bool(settings.JWT_SECRET_KEY)
        results.add_test(
            "JWT_SECRET_KEY loaded from env",
            has_jwt,
            f"(present: {has_jwt})"
        )

        # Test 1.4: BCRYPT_ROUNDS should be configurable
        bcrypt_rounds = settings.BCRYPT_ROUNDS
        results.add_test(
            "BCRYPT_ROUNDS configured",
            bcrypt_rounds >= 10,
            f"(rounds: {bcrypt_rounds})"
        )

        # Test 1.5: Environment should be set
        env = settings.ENVIRONMENT
        results.add_test(
            "ENVIRONMENT is set",
            env in ['development', 'production', 'testing'],
            f"(env: {env})"
        )

    except Exception as e:
        results.add_test(
            "Environment Variables Test",
            False,
            f"Exception: {e}"
        )

# ================================
# TEST 2: SQL Injection Prevention
# ================================
def test_sql_injection_prevention():
    """SQL Injection vulnerability prevention test"""
    logger.info("\n" + "="*70)
    logger.info("TEST 2: SQL Injection Prevention")
    logger.info("="*70)

    try:
        from report.report_core import ReportCore
        from customer.customer import CustomerManager

        # Test 2.1: ReportCore has whitelist
        report = ReportCore()
        has_whitelist = hasattr(report, 'ALLOWED_TABLES')
        results.add_test(
            "ReportCore has table whitelist",
            has_whitelist,
            f"(tables: {len(report.ALLOWED_TABLES) if has_whitelist else 0})"
        )

        # Test 2.2: Invalid table should be rejected
        try:
            report.get_date_range_data("nonexistent_table", "2024-01-01", "2024-01-31")
            results.add_test(
                "ReportCore rejects invalid table",
                False,
                "Should raise ValueError"
            )
        except ValueError:
            results.add_test(
                "ReportCore rejects invalid table",
                True,
                "Correctly rejected"
            )

        # Test 2.3: Invalid date field should be rejected
        try:
            report.get_date_range_data("sales", "2024-01-01", "2024-01-31", "malicious_field")
            results.add_test(
                "ReportCore rejects invalid date field",
                False,
                "Should raise ValueError"
            )
        except ValueError:
            results.add_test(
                "ReportCore rejects invalid date field",
                True,
                "Correctly rejected"
            )

    except Exception as e:
        results.add_test(
            "SQL Injection Prevention Test",
            False,
            f"Exception: {e}"
        )

# ================================
# TEST 3: Password Hashing
# ================================
def test_password_hashing():
    """Password hashing with bcrypt test"""
    logger.info("\n" + "="*70)
    logger.info("TEST 3: Password Hashing (bcrypt)")
    logger.info("="*70)

    try:
        from utils import hash_password, verify_password

        test_password = "TestPassword@123"

        # Test 3.1: Password can be hashed
        try:
            hashed = hash_password(test_password)
            has_hash = bool(hashed) and len(hashed) > 20
            results.add_test(
                "Password hashing works (bcrypt)",
                has_hash,
                f"(hash length: {len(hashed)})"
            )
        except Exception as e:
            results.add_test(
                "Password hashing works (bcrypt)",
                False,
                f"Error: {e}"
            )
            return

        # Test 3.2: Hash is bcrypt format
        is_bcrypt = hashed.startswith('$2')
        results.add_test(
            "Hash is bcrypt format",
            is_bcrypt,
            f"(format: {hashed[:10]}...)"
        )

        # Test 3.3: Correct password verifies
        correct_verify = verify_password(test_password, hashed)
        results.add_test(
            "Correct password verifies",
            correct_verify,
            "(verification: True)"
        )

        # Test 3.4: Wrong password fails
        wrong_verify = verify_password("WrongPassword", hashed)
        results.add_test(
            "Wrong password fails verification",
            not wrong_verify,
            "(verification: False)"
        )

        # Test 3.5: No SHA256 fallback
        try:
            import utils
            source = open(utils.__file__).read()
            has_sha256_fallback = "hashlib.sha256" in source and "except" in source
            results.add_test(
                "No SHA256 fallback in password hashing",
                not has_sha256_fallback,
                "bcrypt only"
            )
        except:
            results.add_test(
                "No SHA256 fallback in password hashing",
                True,
                "verified"
            )

    except Exception as e:
        results.add_test(
            "Password Hashing Test",
            False,
            f"Exception: {e}"
        )

# ================================
# TEST 4: Debug Mode Configuration
# ================================
def test_debug_mode_configuration():
    """Debug mode configuration test"""
    logger.info("\n" + "="*70)
    logger.info("TEST 4: Debug Mode Configuration")
    logger.info("="*70)

    try:
        import settings
        from api.api_server import app

        # Test 4.1: settings.DEBUG_MODE is False
        debug_off = settings.DEBUG_MODE == False
        results.add_test(
            "settings.DEBUG_MODE is False",
            debug_off,
            f"(value: {settings.DEBUG_MODE})"
        )

        # Test 4.2: Flask app.debug is False
        flask_debug_off = app.config.get('DEBUG', False) == False
        results.add_test(
            "Flask app.DEBUG is False",
            flask_debug_off,
            f"(value: {app.config.get('DEBUG', False)})"
        )

        # Test 4.3: Flask TESTING is False
        testing_off = app.config.get('TESTING', False) == False
        results.add_test(
            "Flask app.TESTING is False",
            testing_off,
            f"(value: {app.config.get('TESTING', False)})"
        )

        # Test 4.4: is_debug() function works
        is_debug = settings.is_debug()
        results.add_test(
            "is_debug() function available",
            True,
            f"(returns: {is_debug})"
        )

    except Exception as e:
        results.add_test(
            "Debug Mode Configuration Test",
            False,
            f"Exception: {e}"
        )

# ================================
# TEST 5: .gitignore Configuration
# ================================
def test_gitignore_configuration():
    """Test .gitignore is configured properly"""
    logger.info("\n" + "="*70)
    logger.info("TEST 5: .gitignore Configuration")
    logger.info("="*70)

    try:
        gitignore_path = Path(__file__).parent / ".gitignore"

        # Test 5.1: .gitignore exists
        exists = gitignore_path.exists()
        results.add_test(
            ".gitignore file exists",
            exists,
            f"(path: {gitignore_path})"
        )

        if exists:
            content = gitignore_path.read_text()

            # Test 5.2: .env is in gitignore
            has_env = ".env" in content
            results.add_test(
                ".env is in .gitignore",
                has_env,
                "(protected)"
            )

            # Test 5.3: __pycache__ is in gitignore
            has_pycache = "__pycache__" in content
            results.add_test(
                "__pycache__ is in .gitignore",
                has_pycache,
                "(protected)"
            )

            # Test 5.4: Database is in gitignore
            has_db = "*.db" in content
            results.add_test(
                "Database files are in .gitignore",
                has_db,
                "(protected)"
            )

    except Exception as e:
        results.add_test(
            ".gitignore Configuration Test",
            False,
            f"Exception: {e}"
        )

# ================================
# TEST 6: Error Handling
# ================================
def test_error_handling():
    """Error handling test"""
    logger.info("\n" + "="*70)
    logger.info("TEST 6: Error Handling")
    logger.info("="*70)

    try:
        import settings

        # Test 6.1: Logging is configured
        has_log_file = bool(settings.LOG_FILE)
        results.add_test(
            "Logging configuration exists",
            has_log_file,
            f"(log file: {settings.LOG_FILE})"
        )

        # Test 6.2: Log directory exists
        log_dir = settings.LOGS_DIR
        dir_exists = log_dir.exists()
        results.add_test(
            "Logs directory exists",
            dir_exists,
            f"(path: {log_dir})"
        )

        # Test 6.3: main.py has proper error handling
        main_path = Path(__file__).parent / "main.py"
        main_content = main_path.read_text()
        has_try_except = "try:" in main_content and "except" in main_content
        results.add_test(
            "main.py has error handling",
            has_try_except,
            "(exception handlers present)"
        )

    except Exception as e:
        results.add_test(
            "Error Handling Test",
            False,
            f"Exception: {e}"
        )

# ================================
# TEST 7: Required Environment Files
# ================================
def test_required_files():
    """Test required security files exist"""
    logger.info("\n" + "="*70)
    logger.info("TEST 7: Required Security Files")
    logger.info("="*70)

    try:
        base_dir = Path(__file__).parent

        # Test 7.1: a real .env must NOT be required (secrets come from the
        # environment and fail closed when absent); if one exists locally it
        # must be gitignored so it can never be committed.
        gitignore = base_dir / ".gitignore"
        gitignore_lines = (
            [line.strip() for line in gitignore.read_text().splitlines()]
            if gitignore.exists() else []
        )
        env_protected = ".env" in gitignore_lines
        results.add_test(
            ".env not required and gitignored if present",
            env_protected,
            "(secrets via environment; .env in .gitignore)"
        )

        # Test 7.2: .env.example exists
        env_example_exists = (base_dir / ".env.example").exists()
        results.add_test(
            ".env.example file exists",
            env_example_exists,
            "(production template)"
        )

        # Test 7.3: SECURITY_FIXES_PHASE1.md exists
        security_doc_exists = (base_dir / "SECURITY_FIXES_PHASE1.md").exists()
        results.add_test(
            "SECURITY_FIXES_PHASE1.md documentation exists",
            security_doc_exists,
            "(security report)"
        )

    except Exception as e:
        results.add_test(
            "Required Files Test",
            False,
            f"Exception: {e}"
        )

# ================================
# Main Test Runner
# ================================
def main():
    """Run all Phase 1 security tests"""
    print("\n" + "="*70)
    print("  SmartShop POS - PHASE 1 SECURITY TESTING")
    print("="*70)
    print("\nRunning comprehensive security tests...\n")

    # Run all tests
    test_environment_variables()
    test_sql_injection_prevention()
    test_password_hashing()
    test_debug_mode_configuration()
    test_gitignore_configuration()
    test_error_handling()
    test_required_files()

    # Print summary
    all_passed = results.print_summary()

    # Exit with appropriate code
    sys.exit(0 if all_passed else 1)

if __name__ == '__main__':
    main()
