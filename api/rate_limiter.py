"""
SmartShop POS - API Rate Limiting
Request throttling এবং quota management
"""
import logging
import time
from typing import Dict, Tuple, Optional
from collections import defaultdict
from datetime import datetime, timedelta
import threading

logger = logging.getLogger(__name__)


class RateLimitEntry:
    """একটি rate limit entry"""

    def __init__(self, max_requests: int, window_seconds: int):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests: list = []  # (timestamp, count) tuples

    def add_request(self) -> bool:
        """
        Request যোগ করুন এবং limit exceeded check করুন

        Returns:
            bool: Request allowed হলে True
        """
        current_time = time.time()
        window_start = current_time - self.window_seconds

        # পুরাতন requests সরান
        self.requests = [(ts, count) for ts, count in self.requests if ts > window_start]

        # বর্তমান window এ requests গণনা করুন
        total_requests = sum(count for ts, count in self.requests)

        if total_requests >= self.max_requests:
            return False

        # নতুন request যোগ করুন
        if self.requests and self.requests[-1][0] == current_time:
            # একই সময়ে একাধিক request
            self.requests[-1] = (current_time, self.requests[-1][1] + 1)
        else:
            self.requests.append((current_time, 1))

        return True

    def get_remaining(self) -> int:
        """বাকি requests count পান"""
        current_time = time.time()
        window_start = current_time - self.window_seconds

        # পুরাতন requests সরান
        self.requests = [(ts, count) for ts, count in self.requests if ts > window_start]

        total_requests = sum(count for ts, count in self.requests)
        return max(0, self.max_requests - total_requests)

    def get_reset_time(self) -> int:
        """কখন limit reset হবে (সেকেন্ডে)"""
        if not self.requests:
            return 0

        oldest_request_time = self.requests[0][0]
        reset_time = oldest_request_time + self.window_seconds
        current_time = time.time()

        return max(0, int(reset_time - current_time))


class RateLimiter:
    """API rate limiting system"""

    def __init__(self):
        """Initialize rate limiter"""
        self._limits: Dict[str, RateLimitEntry] = defaultdict(
            lambda: RateLimitEntry(100, 60)  # Default: 100 requests per 60 seconds
        )
        self._global_limits: Dict[str, RateLimitEntry] = {}
        self._lock = threading.RLock()

    def set_limit(self, key: str, max_requests: int, window_seconds: int):
        """
        Rate limit সেট করুন

        Args:
            key: User ID বা IP address
            max_requests: সর্বোচ্চ requests
            window_seconds: Time window সেকেন্ডে
        """
        with self._lock:
            self._limits[key] = RateLimitEntry(max_requests, window_seconds)
            logger.debug(f"Rate limit set: {key} - {max_requests} requests per {window_seconds}s")

    def set_endpoint_limit(self, endpoint: str, max_requests: int, window_seconds: int):
        """
        Endpoint-specific rate limit সেট করুন

        Args:
            endpoint: Endpoint path
            max_requests: সর্বোচ্চ requests
            window_seconds: Time window সেকেন্ডে
        """
        with self._lock:
            key = f"endpoint:{endpoint}"
            self._global_limits[key] = RateLimitEntry(max_requests, window_seconds)
            logger.debug(f"Endpoint rate limit set: {endpoint}")

    def is_allowed(self, key: str, endpoint: str = None) -> Tuple[bool, Dict]:
        """
        Request allow করা হলে True return করুন

        Args:
            key: User ID বা IP address
            endpoint: Optional endpoint path

        Returns:
            Tuple of (is_allowed, rate_limit_info)
        """
        with self._lock:
            # User rate limit check করুন
            user_limit = self._limits[key]
            user_allowed = user_limit.add_request()

            rate_info = {
                'limit': user_limit.max_requests,
                'remaining': user_limit.get_remaining(),
                'reset_in': user_limit.get_reset_time()
            }

            if not user_allowed:
                logger.warning(f"Rate limit exceeded for: {key}")
                return False, rate_info

            # Endpoint rate limit check করুন (যদি থাকে)
            if endpoint:
                endpoint_key = f"endpoint:{endpoint}"
                if endpoint_key in self._global_limits:
                    endpoint_limit = self._global_limits[endpoint_key]
                    endpoint_allowed = endpoint_limit.add_request()

                    if not endpoint_allowed:
                        logger.warning(f"Endpoint rate limit exceeded: {endpoint}")
                        return False, rate_info

            return True, rate_info

    def get_status(self, key: str) -> Dict:
        """Rate limit status পান"""
        with self._lock:
            limit = self._limits.get(key)
            if not limit:
                return {'limited': False, 'requests': 0, 'max': 0}

            return {
                'limited': True,
                'requests': limit.max_requests - limit.get_remaining(),
                'max': limit.max_requests,
                'remaining': limit.get_remaining(),
                'reset_in': limit.get_reset_time()
            }

    def reset(self, key: str):
        """User এর rate limit reset করুন"""
        with self._lock:
            if key in self._limits:
                self._limits[key].requests.clear()
                logger.info(f"Rate limit reset for: {key}")

    def cleanup(self):
        """পুরাতন entries clean করুন"""
        with self._lock:
            # বর্তমানে কাজ করা হচ্ছে না entries রিমুভ করুন
            inactive_keys = []
            for key, limit in self._limits.items():
                if not limit.requests:
                    inactive_keys.append(key)

            for key in inactive_keys:
                del self._limits[key]

            logger.debug(f"Cleaned up {len(inactive_keys)} inactive rate limit entries")


# Global rate limiter instance
_rate_limiter = None


def get_rate_limiter() -> RateLimiter:
    """গ্লোবাল RateLimiter পান"""
    global _rate_limiter
    if _rate_limiter is None:
        _rate_limiter = RateLimiter()

        # Default limits সেট করুন
        _rate_limiter.set_endpoint_limit('/api/login', 5, 300)  # 5 requests per 5 minutes
        _rate_limiter.set_endpoint_limit('/api/sales', 100, 60)  # 100 requests per minute
        _rate_limiter.set_endpoint_limit('/api/products', 50, 60)  # 50 requests per minute
        _rate_limiter.set_endpoint_limit('/api/customers', 50, 60)  # 50 requests per minute

    return _rate_limiter


def rate_limit(max_requests: int = 100, window_seconds: int = 60):
    """
    Rate limiting decorator

    Usage:
        @app.route('/api/endpoint')
        @rate_limit(max_requests=50, window_seconds=60)
        def endpoint():
            return jsonify({'status': 'ok'})
    """
    def decorator(f):
        from functools import wraps
        from flask import request, jsonify

        @wraps(f)
        def decorated_function(*args, **kwargs):
            limiter = get_rate_limiter()

            # Client identifier পান (IP বা user ID)
            client_id = request.remote_addr
            if hasattr(request, 'user_id'):
                client_id = f"user:{request.user_id}"

            # Request allowed check করুন
            allowed, rate_info = limiter.is_allowed(client_id, request.path)

            if not allowed:
                return jsonify({
                    'success': False,
                    'message': 'Rate limit exceeded',
                    'error': 'rate_limit_exceeded',
                    'retry_after': rate_info['reset_in']
                }), 429

            return f(*args, **kwargs)

        return decorated_function
    return decorator
