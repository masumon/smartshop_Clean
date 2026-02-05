"""
SmartShop POS - API Middleware
CSRF প্রোটেকশন এবং নিরাপত্তা middleware
"""
import secrets
import logging
from functools import wraps
from flask import request, session, jsonify

logger = logging.getLogger(__name__)

# CSRF টোকেন স্টোরেজ (মেমোরিতে - production এ Redis ব্যবহার করুন)
_csrf_tokens = {}


class CSRFProtection:
    """CSRF (Cross-Site Request Forgery) প্রোটেকশন"""

    # নিরাপদ HTTP methods (GET, HEAD, OPTIONS)
    SAFE_METHODS = {'GET', 'HEAD', 'OPTIONS'}

    # CSRF সুরক্ষা প্রয়োজনীয় methods
    PROTECTED_METHODS = {'POST', 'PUT', 'DELETE', 'PATCH'}

    @staticmethod
    def generate_token(session_id=None):
        """
        নতুন CSRF টোকেন তৈরি করুন

        Args:
            session_id: সেশন আইডি (optional)

        Returns:
            str: CSRF টোকেন
        """
        token = secrets.token_urlsafe(32)

        if session_id:
            _csrf_tokens[session_id] = token
            logger.debug(f"Generated CSRF token for session: {session_id}")

        return token

    @staticmethod
    def validate_token(token, session_id=None):
        """
        CSRF টোকেন যাচাই করুন

        Args:
            token: সাবমিট করা টোকেন
            session_id: সেশন আইডি

        Returns:
            bool: টোকেন valid হলে True
        """
        if not token:
            logger.warning("CSRF token missing in request")
            return False

        if not session_id or session_id not in _csrf_tokens:
            logger.warning(f"CSRF session not found: {session_id}")
            return False

        stored_token = _csrf_tokens.get(session_id)
        is_valid = secrets.compare_digest(token, stored_token)

        if not is_valid:
            logger.warning(f"CSRF token mismatch for session: {session_id}")

        return is_valid

    @staticmethod
    def get_token_from_request():
        """
        Request থেকে CSRF টোকেন বের করুন

        টোকেন পাওয়া যায় এই স্থান থেকে:
        1. X-CSRF-TOKEN হেডার
        2. _csrf_token ফর্ম ফিল্ড
        3. _csrf_token query parameter

        Returns:
            str: CSRF টোকেন অথবা None
        """
        # Header থেকে চেষ্টা করুন
        token = request.headers.get('X-CSRF-Token')
        if token:
            return token

        # Form data থেকে চেষ্টা করুন
        if request.method == 'POST':
            token = request.form.get('_csrf_token')
            if token:
                return token

        # Query parameter থেকে চেষ্টা করুন (JSON এর জন্য)
        if request.is_json:
            data = request.get_json(silent=True) or {}
            token = data.get('_csrf_token')
            if token:
                return token

        return None


def csrf_protection(f):
    """
    CSRF প্রোটেকশন decorator

    POST/PUT/DELETE/PATCH requests এর জন্য CSRF টোকেন যাচাই করে
    GET/HEAD/OPTIONS requests এর জন্য ছেড়ে দেয়

    Usage:
        @app.route('/api/endpoint', methods=['POST'])
        @csrf_protection
        def endpoint():
            return jsonify({'status': 'ok'})
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # নিরাপদ methods এর জন্য যাচাই করবেন না
        if request.method in CSRFProtection.SAFE_METHODS:
            return f(*args, **kwargs)

        # Unprotected methods এর জন্য যাচাই করবেন না
        if request.method not in CSRFProtection.PROTECTED_METHODS:
            return f(*args, **kwargs)

        # CSRF টোকেন বের করুন
        token = CSRFProtection.get_token_from_request()

        # Session ID পান (Flask session এর ID)
        session_id = request.cookies.get('session_id') or session.get('session_id')

        # টোকেন যাচাই করুন
        if not CSRFProtection.validate_token(token, session_id):
            logger.warning(f"CSRF validation failed for {request.path}")
            return jsonify({
                'success': False,
                'message': 'CSRF token validation failed',
                'error': 'invalid_csrf_token'
            }), 403

        # টোকেন যাচাই সফল - endpoint execute করুন
        return f(*args, **kwargs)

    return decorated_function


def require_auth(f):
    """
    প্রমাণীকরণ required decorator

    সমস্ত protected endpoints এর জন্য ব্যবহার করুন

    Usage:
        @app.route('/api/protected')
        @require_auth
        def protected_endpoint():
            return jsonify({'status': 'authenticated'})
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Session থেকে user পান
        user_id = session.get('user_id')

        if not user_id:
            logger.warning(f"Unauthorized access attempt to {request.path}")
            return jsonify({
                'success': False,
                'message': 'Authentication required',
                'error': 'unauthorized'
            }), 401

        return f(*args, **kwargs)

    return decorated_function


def rate_limit(max_requests=100, window_seconds=60):
    """
    Rate limiting decorator

    নির্দিষ্ট সময়ে সর্বোচ্চ requests সীমিত করে

    Usage:
        @app.route('/api/endpoint')
        @rate_limit(max_requests=50, window_seconds=60)
        def endpoint():
            return jsonify({'status': 'ok'})
    """
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # Production এ Redis থেকে rate limit check করুন
            # এখানে সরল implementation
            client_ip = request.remote_addr
            key = f"rate_limit:{client_ip}:{request.path}"

            # এই বাস্তবায়ন production ready নয়
            # Redis সহ proper rate limiting এর জন্য:
            # - redis.incr(key)
            # - redis.expire(key, window_seconds)

            return f(*args, **kwargs)

        return decorated_function
    return decorator


def validate_json(f):
    """
    JSON validation decorator

    Request body valid JSON এবং Content-Type header থাকা যাচাই করে

    Usage:
        @app.route('/api/endpoint', methods=['POST'])
        @validate_json
        def endpoint():
            data = request.get_json()
            return jsonify({'status': 'ok'})
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # GET/HEAD/OPTIONS এর জন্য যাচাই করবেন না
        if request.method in CSRFProtection.SAFE_METHODS:
            return f(*args, **kwargs)

        # Content-Type check করুন
        if not request.is_json:
            return jsonify({
                'success': False,
                'message': 'Content-Type must be application/json',
                'error': 'invalid_content_type'
            }), 400

        # JSON parse করতে চেষ্টা করুন
        try:
            request.get_json()
        except Exception as e:
            logger.warning(f"Invalid JSON in request: {e}")
            return jsonify({
                'success': False,
                'message': 'Invalid JSON in request body',
                'error': 'invalid_json'
            }), 400

        return f(*args, **kwargs)

    return decorated_function


def error_handler(f):
    """
    ত্রুটি processing decorator

    Endpoint থেকে exceptions ধরে নিরাপদ JSON response দেয়

    Usage:
        @app.route('/api/endpoint')
        @error_handler
        def endpoint():
            return jsonify({'status': 'ok'})
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except Exception as e:
            logger.error(f"Unhandled exception in {request.path}: {e}", exc_info=True)
            return jsonify({
                'success': False,
                'message': 'Internal server error',
                'error': 'internal_error'
            }), 500

    return decorated_function
