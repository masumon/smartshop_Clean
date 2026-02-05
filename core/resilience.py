"""
SmartShop POS - Error Recovery & Resilience
Retry mechanisms, circuit breakers, এবং graceful degradation
"""
import logging
import time
from typing import Callable, Any, Optional, Tuple
from enum import Enum
from functools import wraps
import random

logger = logging.getLogger(__name__)


class CircuitState(Enum):
    """Circuit breaker states"""
    CLOSED = "closed"      # Everything is normal
    OPEN = "open"          # Failures detected, rejecting requests
    HALF_OPEN = "half_open"  # Testing if service recovered


class CircuitBreaker:
    """
    Circuit breaker pattern implementation
    Fail fast এবং automatic recovery
    """

    def __init__(self, name: str, failure_threshold: int = 5, recovery_timeout: int = 60):
        """
        Initialize circuit breaker

        Args:
            name: Circuit breaker নাম
            failure_threshold: কতগুলো failures পরে open হবে
            recovery_timeout: কত সেকেন্ড পরে recovery attempt করবে
        """
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.state = CircuitState.CLOSED
        self.failure_count = 0
        self.last_failure_time = None
        self.success_count = 0

    def call(self, func: Callable, *args, **kwargs) -> Any:
        """
        Circuit breaker এর মাধ্যমে function call করুন

        Returns:
            Function result অথবা exception
        """
        if self.state == CircuitState.OPEN:
            if self._should_attempt_reset():
                self.state = CircuitState.HALF_OPEN
                self.success_count = 0
                logger.info(f"Circuit {self.name} -> HALF_OPEN (attempting recovery)")
            else:
                raise Exception(f"Circuit {self.name} is OPEN")

        try:
            result = func(*args, **kwargs)
            self._on_success()
            return result

        except Exception as e:
            self._on_failure()
            raise

    def _should_attempt_reset(self) -> bool:
        """Recovery timeout pass হয়েছে কিনা check করুন"""
        if self.last_failure_time is None:
            return True

        elapsed = time.time() - self.last_failure_time
        return elapsed >= self.recovery_timeout

    def _on_success(self):
        """Success এর পরে state update করুন"""
        self.failure_count = 0

        if self.state == CircuitState.HALF_OPEN:
            self.success_count += 1
            if self.success_count >= 3:  # 3 successful calls দরকার recovery এর জন্য
                self.state = CircuitState.CLOSED
                logger.info(f"Circuit {self.name} -> CLOSED (recovered)")

    def _on_failure(self):
        """Failure এর পরে state update করুন"""
        self.failure_count += 1
        self.last_failure_time = time.time()

        if self.failure_count >= self.failure_threshold:
            self.state = CircuitState.OPEN
            logger.error(f"Circuit {self.name} -> OPEN (threshold reached)")

        if self.state == CircuitState.HALF_OPEN:
            self.state = CircuitState.OPEN
            self.success_count = 0

    def get_status(self) -> dict:
        """Circuit breaker status পান"""
        return {
            'name': self.name,
            'state': self.state.value,
            'failure_count': self.failure_count,
            'threshold': self.failure_threshold
        }


class RetryPolicy:
    """
    Retry policy with exponential backoff
    """

    def __init__(self, max_attempts: int = 3, backoff_factor: float = 2.0, max_delay: float = 60.0):
        """
        Initialize retry policy

        Args:
            max_attempts: সর্বোচ্চ retry attempts
            backoff_factor: Exponential backoff factor
            max_delay: সর্বোচ্চ delay (seconds)
        """
        self.max_attempts = max_attempts
        self.backoff_factor = backoff_factor
        self.max_delay = max_delay

    def execute(self, func: Callable, *args, **kwargs) -> Any:
        """
        Retry logic সহ function execute করুন

        Returns:
            Function result
        """
        attempt = 0
        last_exception = None

        while attempt < self.max_attempts:
            try:
                return func(*args, **kwargs)
            except Exception as e:
                last_exception = e
                attempt += 1

                if attempt < self.max_attempts:
                    delay = min(
                        self.backoff_factor ** (attempt - 1),
                        self.max_delay
                    )
                    # Jitter যোগ করুন thundering herd prevent করতে
                    delay += random.uniform(0, delay * 0.1)

                    logger.warning(
                        f"Attempt {attempt} failed, retrying in {delay:.2f}s: {e}"
                    )
                    time.sleep(delay)

        logger.error(f"All {self.max_attempts} attempts failed")
        raise last_exception


class Fallback:
    """
    Fallback strategy for graceful degradation
    """

    def __init__(self, default_value: Any = None):
        """
        Initialize fallback

        Args:
            default_value: ডিফল্ট value যখন primary function fail হয়
        """
        self.default_value = default_value
        self.fallback_func: Optional[Callable] = None

    def set_fallback(self, func: Callable):
        """Fallback function সেট করুন"""
        self.fallback_func = func
        return self

    def execute(self, primary_func: Callable, *args, **kwargs) -> Any:
        """
        Primary function execute করুন, fail হলে fallback try করুন

        Returns:
            Primary result অথবা fallback result
        """
        try:
            return primary_func(*args, **kwargs)
        except Exception as e:
            logger.warning(f"Primary function failed: {e}")

            if self.fallback_func:
                try:
                    logger.info("Attempting fallback...")
                    return self.fallback_func(*args, **kwargs)
                except Exception as fallback_error:
                    logger.error(f"Fallback also failed: {fallback_error}")

            logger.info(f"Returning default value: {self.default_value}")
            return self.default_value


# Decorators
def circuit_breaker(name: str, failure_threshold: int = 5, recovery_timeout: int = 60):
    """
    Circuit breaker decorator

    Usage:
        @circuit_breaker('database', failure_threshold=5)
        def query_database():
            pass
    """
    breaker = CircuitBreaker(name, failure_threshold, recovery_timeout)

    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            return breaker.call(f, *args, **kwargs)

        wrapper.breaker = breaker
        return wrapper

    return decorator


def retry_with_backoff(max_attempts: int = 3, backoff_factor: float = 2.0):
    """
    Retry with exponential backoff decorator

    Usage:
        @retry_with_backoff(max_attempts=3)
        def unstable_operation():
            pass
    """
    policy = RetryPolicy(max_attempts, backoff_factor)

    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            return policy.execute(f, *args, **kwargs)

        return wrapper

    return decorator


def with_fallback(default_value: Any = None):
    """
    Graceful fallback decorator

    Usage:
        @with_fallback(default_value=[])
        def get_data():
            pass
    """
    fallback = Fallback(default_value)

    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            return fallback.execute(f, *args, **kwargs)

        return wrapper

    return decorator


# Resilience utilities
class HealthCheck:
    """Service health checking"""

    def __init__(self):
        self.checks: dict = {}
        self.last_check: dict = {}

    def register_check(self, name: str, check_func: Callable):
        """Health check register করুন"""
        self.checks[name] = check_func

    def run_all_checks(self) -> Tuple[bool, dict]:
        """সব health checks run করুন

        Returns:
            Tuple of (all_healthy, results_dict)
        """
        results = {}
        all_healthy = True

        for name, check_func in self.checks.items():
            try:
                result = check_func()
                results[name] = {'healthy': result, 'error': None}
                all_healthy = all_healthy and result
            except Exception as e:
                results[name] = {'healthy': False, 'error': str(e)}
                all_healthy = False

        self.last_check = results
        return all_healthy, results

    def get_status(self) -> dict:
        """Current status পান"""
        return self.last_check


# Global instances
_circuit_breakers: dict = {}
_health_check = HealthCheck()


def get_circuit_breaker(name: str) -> CircuitBreaker:
    """Named circuit breaker পান"""
    if name not in _circuit_breakers:
        _circuit_breakers[name] = CircuitBreaker(name)
    return _circuit_breakers[name]


def get_health_check() -> HealthCheck:
    """Global health check instance পান"""
    return _health_check
