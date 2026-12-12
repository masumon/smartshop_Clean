"""
SmartShop POS - Phase 3 Resilience Tests
Rate limiting, circuit breakers, এবং error recovery
"""
import sys
import os
import unittest
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from api.rate_limiter import get_rate_limiter, RateLimiter
from core.resilience import CircuitBreaker, RetryPolicy, get_circuit_breaker, get_health_check


class TestRateLimiting(unittest.TestCase):
    """Rate limiting টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        self.limiter = get_rate_limiter()

    def test_rate_limit_allows_requests_within_limit(self):
        """Limit এর মধ্যে requests allow হওয়া উচিত"""
        # 5 requests প্রথম window এ allow করা উচিত
        for i in range(5):
            allowed, info = self.limiter.is_allowed("user1", "/api/test")
            self.assertTrue(allowed)

        print("✓ Requests within limit are allowed")

    def test_rate_limit_rejects_exceeded_requests(self):
        """Limit exceed হলে reject হওয়া উচিত"""
        self.limiter.set_limit("user2", max_requests=3, window_seconds=60)

        # 3টি requests allow হওয়া উচিত
        for i in range(3):
            allowed, info = self.limiter.is_allowed("user2")
            self.assertTrue(allowed)

        # 4th request reject হওয়া উচিত
        allowed, info = self.limiter.is_allowed("user2")
        self.assertFalse(allowed)

        print("✓ Requests exceeding limit are rejected")

    def test_rate_limit_provides_info(self):
        """Rate limit info প্রদান করা উচিত"""
        allowed, info = self.limiter.is_allowed("user3")

        self.assertIn('limit', info)
        self.assertIn('remaining', info)
        self.assertIn('reset_in', info)

        print(f"✓ Rate limit info provided: {info}")

    def test_endpoint_specific_limits(self):
        """Endpoint-specific limits work করা উচিত"""
        self.limiter.set_endpoint_limit('/api/login', 2, 60)

        # প্রথম দুটি requests allowed
        for i in range(2):
            allowed, info = self.limiter.is_allowed("user4", "/api/login")
            self.assertTrue(allowed)

        # তৃতীয় request rejected
        allowed, info = self.limiter.is_allowed("user4", "/api/login")
        self.assertFalse(allowed)

        print("✓ Endpoint-specific rate limits work correctly")


class TestCircuitBreaker(unittest.TestCase):
    """Circuit breaker টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        pass

    def test_circuit_breaker_closes_on_success(self):
        """Success এ circuit breaker closed থাকা উচিত"""
        breaker = CircuitBreaker("test_closed", failure_threshold=3)

        def success_func():
            return "OK"

        result = breaker.call(success_func)
        self.assertEqual(result, "OK")
        self.assertEqual(breaker.state.value, "closed")

        print("✓ Circuit breaker stays CLOSED on success")

    def test_circuit_breaker_opens_on_threshold(self):
        """Threshold reach করলে open হওয়া উচিত"""
        breaker = CircuitBreaker("test_open", failure_threshold=2)

        def failing_func():
            raise Exception("Service error")

        # প্রথম দুটি failure
        for i in range(2):
            with self.assertRaises(Exception):
                breaker.call(failing_func)

        # Circuit এখন open হওয়া উচিত
        self.assertEqual(breaker.state.value, "open")

        # পরবর্তী call তৎক্ষণাৎ reject হওয়া উচিত
        with self.assertRaises(Exception):
            breaker.call(failing_func)

        print("✓ Circuit breaker opens on threshold")

    def test_circuit_breaker_attempts_recovery(self):
        """Recovery timeout pass হলে recovery attempt করা উচিত"""
        breaker = CircuitBreaker("test_recovery", failure_threshold=1, recovery_timeout=1)

        def failing_func():
            raise Exception("Error")

        # Circuit open করুন
        with self.assertRaises(Exception):
            breaker.call(failing_func)

        # Recovery timeout পর্যন্ত অপেক্ষা করুন
        time.sleep(1.1)

        # Recovery is lazy: the breaker only moves to half_open when the
        # next call attempts recovery, not merely because time passed.
        result = breaker.call(lambda: "OK")
        self.assertEqual(result, "OK")
        self.assertEqual(breaker.state.value, "half_open")

        print("✓ Circuit breaker attempts recovery after timeout")

    def test_circuit_breaker_status(self):
        """Circuit breaker status পাওয়া যায়"""
        breaker = get_circuit_breaker("status_test")
        status = breaker.get_status()

        self.assertIn('name', status)
        self.assertIn('state', status)
        self.assertIn('failure_count', status)

        print(f"✓ Circuit breaker status available: {status}")


class TestRetryPolicy(unittest.TestCase):
    """Retry policy টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        self.policy = RetryPolicy(max_attempts=3, backoff_factor=1.5)

    def test_retry_succeeds_on_success(self):
        """Success attempt সাফল্য পায়"""
        def success_func():
            return "Success"

        result = self.policy.execute(success_func)
        self.assertEqual(result, "Success")

        print("✓ Retry succeeds on first attempt")

    def test_retry_retries_on_failure(self):
        """Failure এ retry করা উচিত"""
        self.attempt_count = 0

        def failing_then_success():
            self.attempt_count += 1
            if self.attempt_count < 2:
                raise Exception("Temporary failure")
            return "Success"

        result = self.policy.execute(failing_then_success)
        self.assertEqual(result, "Success")
        self.assertEqual(self.attempt_count, 2)

        print(f"✓ Retry succeeds after {self.attempt_count - 1} failures")

    def test_retry_exhausts_attempts(self):
        """সব attempts exhaust হলে exception raise হয়"""
        def always_fails():
            raise Exception("Always fails")

        with self.assertRaises(Exception):
            self.policy.execute(always_fails)

        print("✓ Retry exhausts all attempts and raises exception")

    def test_retry_with_exponential_backoff(self):
        """Exponential backoff দিয়ে retry করা উচিত"""
        policy = RetryPolicy(max_attempts=2, backoff_factor=2.0, max_delay=5.0)
        start_time = time.time()

        def always_fails():
            raise Exception("Fails")

        with self.assertRaises(Exception):
            policy.execute(always_fails)

        elapsed = time.time() - start_time
        # অন্তত 1+ সেকেন্ড backoff হওয়া উচিত
        self.assertGreater(elapsed, 0.5)

        print(f"✓ Exponential backoff applied ({elapsed:.2f}s delay)")


class TestHealthCheck(unittest.TestCase):
    """Health check টেস্ট"""

    def setUp(self):
        """প্রতিটি test এর আগে setup"""
        self.health_check = get_health_check()

    def test_register_health_check(self):
        """Health check register করা যায়"""
        def db_check():
            return True

        self.health_check.register_check("database", db_check)
        print("✓ Health check registered")

    def test_run_all_health_checks(self):
        """সব health checks run করা যায়"""
        def passing_check():
            return True

        def failing_check():
            return False

        hc = get_health_check()
        hc.register_check("pass", passing_check)
        hc.register_check("fail", failing_check)

        all_healthy, results = hc.run_all_checks()

        self.assertFalse(all_healthy)
        self.assertTrue(results["pass"]["healthy"])
        self.assertFalse(results["fail"]["healthy"])

        print(f"✓ Health checks run: {len(results)} checks, all_healthy={all_healthy}")

    def test_health_check_with_exception(self):
        """Exception handling in health checks"""
        def error_check():
            raise Exception("Check error")

        hc = get_health_check()
        hc.register_check("error", error_check)

        all_healthy, results = hc.run_all_checks()

        self.assertFalse(all_healthy)
        self.assertFalse(results["error"]["healthy"])
        self.assertIsNotNone(results["error"]["error"])

        print("✓ Health check handles exceptions gracefully")


# ============================================
# Test Runner
# ============================================

def run_resilience_tests():
    """সব resilience tests run করুন"""
    print("\n" + "="*60)
    print("SmartShop POS - Phase 3 Resilience Tests")
    print("="*60 + "\n")

    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    suite.addTests(loader.loadTestsFromTestCase(TestRateLimiting))
    suite.addTests(loader.loadTestsFromTestCase(TestCircuitBreaker))
    suite.addTests(loader.loadTestsFromTestCase(TestRetryPolicy))
    suite.addTests(loader.loadTestsFromTestCase(TestHealthCheck))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("\n" + "="*60)
    print("RESILIENCE TEST SUMMARY")
    print("="*60)
    print(f"Tests Run: {result.testsRun}")
    print(f"Successes: {result.testsRun - len(result.failures) - len(result.errors)}")
    print(f"Failures: {len(result.failures)}")
    print(f"Errors: {len(result.errors)}")

    if result.wasSuccessful():
        print("\n✅ ALL RESILIENCE TESTS PASSED!")
        return 0
    else:
        print("\n❌ SOME RESILIENCE TESTS FAILED")
        return 1


if __name__ == '__main__':
    exit_code = run_resilience_tests()
    sys.exit(exit_code)
