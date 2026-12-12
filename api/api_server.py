"""
SmartShop POS - API Server
নিরাপদ Flask API সার্ভার (Debug mode সম্পূর্ণ বন্ধ)
"""
import logging
from datetime import datetime, timezone
from flask import Flask, jsonify, request
from flask_cors import CORS
import settings
from api.middleware import CSRFProtection

# Setup logging
logger = logging.getLogger(__name__)

app = Flask(__name__)

# ================================
# SECURITY: Production-safe configuration
# ================================
app.config['SECRET_KEY'] = settings.API_SECRET_KEY
app.config['ENV'] = settings.ENVIRONMENT
app.config['DEBUG'] = False  # NEVER enable debug in production!
app.config['TESTING'] = False

# CORS configuration
CORS(app, origins=settings.API_CORS_ORIGINS)

# CSRF Protection initialization
@app.before_request
def init_csrf_protection():
    """প্রতিটি request এর জন্য CSRF প্রোটেকশন প্রস্তুত করুন"""
    # Session নেই হলে নতুন তৈরি করুন
    from flask import session as flask_session
    if 'session_id' not in flask_session:
        flask_session['session_id'] = CSRFProtection.generate_token()
        # সেশন ID সহ CSRF token generate করুন
        csrf_token = CSRFProtection.generate_token(flask_session['session_id'])
        flask_session['csrf_token'] = csrf_token

# Error handlers
@app.errorhandler(400)
def bad_request(error):
    """400 Bad Request Error Handler"""
    return jsonify({
        'success': False,
        'error': 'Bad Request',
        'message': 'Invalid request format'
    }), 400

@app.errorhandler(401)
def unauthorized(error):
    """401 Unauthorized Error Handler"""
    return jsonify({
        'success': False,
        'error': 'Unauthorized',
        'message': 'Authentication required'
    }), 401

@app.errorhandler(403)
def forbidden(error):
    """403 Forbidden Error Handler"""
    return jsonify({
        'success': False,
        'error': 'Forbidden',
        'message': 'Access denied'
    }), 403

@app.errorhandler(404)
def not_found(error):
    """404 Not Found Error Handler"""
    return jsonify({
        'success': False,
        'error': 'Not Found',
        'message': 'Requested resource not found'
    }), 404

@app.errorhandler(500)
def internal_error(error):
    """500 Internal Server Error Handler"""
    logger.error(f"Internal server error: {error}", exc_info=True)
    return jsonify({
        'success': False,
        'error': 'Internal Server Error',
        'message': 'An unexpected error occurred'
    }), 500

# CSRF Token endpoint
@app.route('/api/csrf-token', methods=['GET'])
def get_csrf_token():
    """CSRF token পান (Frontend এর জন্য)"""
    from flask import session as flask_session
    token = flask_session.get('csrf_token')
    return jsonify({
        'success': True,
        'csrf_token': token,
        'token_name': 'X-CSRF-Token'
    })

# Health check endpoint
@app.route('/api/health', methods=['GET'])
def health_check():
    """API स्वास्थ्य जांच"""
    return jsonify({
        'status': 'ok',
        'version': settings.APP_VERSION,
        'environment': settings.ENVIRONMENT,
        'debug_mode': False
    })

# Status endpoint
@app.route('/api/status', methods=['GET'])
def status():
    """Detailed API status"""
    return jsonify({
        'success': True,
        'data': {
            'app_name': settings.APP_NAME,
            'version': settings.APP_VERSION,
            'environment': settings.ENVIRONMENT,
            'timestamp': datetime.now(timezone.utc).isoformat()
        }
    })

def run_api_server(host=None, port=None, debug=None):
    """
    API সার্ভার চালান
    SECURITY: Production-safe configuration
    """
    host = host or settings.API_HOST
    port = port or settings.API_PORT

    # CRITICAL: Never use debug mode in production
    if settings.is_production():
        debug = False
    else:
        debug = debug if debug is not None else settings.is_debug()

    logger.info(f"🚀 Starting API Server...")
    logger.info(f"   Host: {host}")
    logger.info(f"   Port: {port}")
    logger.info(f"   Environment: {settings.ENVIRONMENT}")
    logger.info(f"   Debug Mode: {debug}")

    try:
        # Use production-ready server in production
        if settings.is_production():
            logger.warning("⚠️  Running in production mode - Use a production WSGI server (gunicorn/uWSGI)")
            app.run(host=host, port=port, debug=False, use_reloader=False)
        else:
            app.run(host=host, port=port, debug=debug)
    except Exception as e:
        logger.error(f"❌ API Server error: {e}", exc_info=True)
        raise

if __name__ == '__main__':
    run_api_server()
