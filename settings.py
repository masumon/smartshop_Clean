"""
SmartShop POS - Global Settings
সকল মডিউলের জন্য কনফিগারেশন
Environment variables ব্যবহার করে নিরাপদ configuration
"""
import os
import secrets
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Base Directory
BASE_DIR = Path(__file__).resolve().parent

# Application Info
# APP_VERSION comes from version.py - the single source of truth.
from version import __version__ as APP_VERSION

APP_NAME = "SmartShop POS"
APP_DEVELOPER = "Mumain Ahmed"
COMPANY_NAME = "ABO Enterprise"
TIN_NUMBER = os.getenv('TIN_NUMBER', '')
BIN_NUMBER = os.getenv('BIN_NUMBER', '')

# ================================
# SECURITY: Environment-based Configuration
# ================================

# Application Settings
DEBUG_MODE = os.getenv('DEBUG_MODE', 'False').lower() == 'true'
ENVIRONMENT = os.getenv('ENVIRONMENT', 'production')
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')

# Security Keys: production fails closed without real secrets.
# Local development gets an ephemeral random key per process (never predictable).
_PLACEHOLDER_PREFIXES = ('dev-', 'your-', 'change', 'example', 'test-')

def _is_usable_secret(value):
    return bool(value) and len(value) >= 32 and not value.lower().startswith(_PLACEHOLDER_PREFIXES)

def get_required_secret(key_name):
    """Return a real secret from the environment.

    Production: raise if missing/weak/placeholder (fail closed).
    Non-production: ephemeral random key for this process only.
    """
    value = os.getenv(key_name, '')
    if _is_usable_secret(value):
        return value
    if ENVIRONMENT == 'production':
        raise RuntimeError(
            f'{key_name} is not set to a strong secret (>=32 chars). '
            'Set it in the environment before starting in production.'
        )
    return secrets.token_urlsafe(32)

API_SECRET_KEY = get_required_secret('API_SECRET_KEY')
JWT_SECRET_KEY = get_required_secret('JWT_SECRET_KEY')
JWT_EXPIRATION = int(os.getenv('JWT_EXPIRATION_HOURS', '24')) * 3600  # Convert to seconds
BCRYPT_ROUNDS = int(os.getenv('BCRYPT_ROUNDS', '12'))

# Validate critical security settings (relaxed for cloud)
if ENVIRONMENT == 'production':
    if not API_SECRET_KEY:
        raise ValueError("❌ API_SECRET_KEY generation failed!")
    if not JWT_SECRET_KEY:
        raise ValueError("❌ JWT_SECRET_KEY generation failed!")
    if DEBUG_MODE:
        raise ValueError("❌ DEBUG_MODE cannot be True in production!")

# Database Configuration
DATABASE_PATH = BASE_DIR / os.getenv('DATABASE_PATH', 'database/smartshop.db')
DATABASE_BACKUP_DIR = BASE_DIR / os.getenv('DATABASE_BACKUP_PATH', 'database/backups')
DATABASE_URI = f"sqlite:///{DATABASE_PATH}"
DATABASE_ENABLE_WAL = os.getenv('DATABASE_ENABLE_WAL', 'True').lower() == 'true'

# File Paths
LOGS_DIR = BASE_DIR / "logs"
CONFIG_DIR = BASE_DIR / "config"
ASSETS_DIR = BASE_DIR / "assets"
DOCS_DIR = BASE_DIR / "docs"

# Application Settings
AUTO_BACKUP_ENABLED = os.getenv('BACKUP_ENABLED', 'True').lower() == 'true'
AUTO_BACKUP_INTERVAL = 24  # hours
MAX_LOGIN_ATTEMPTS = 5
SESSION_TIMEOUT = 3600  # seconds

# UI Settings
WINDOW_TITLE = f"{APP_NAME} v{APP_VERSION}"
WINDOW_WIDTH = 1280
WINDOW_HEIGHT = 720
THEME_COLOR = "#2563eb"
THEME_DARK = "#1e40af"
THEME_LIGHT = "#dbeafe"
UI_THEME = os.getenv('UI_THEME', 'professional')
UI_LANGUAGE = os.getenv('UI_LANGUAGE', 'bn')
UI_ROWS_PER_PAGE = int(os.getenv('UI_ROWS_PER_PAGE', '50'))

# Currency & Tax
DEFAULT_CURRENCY = "৳"
CURRENCY_SYMBOL = "৳"
CURRENCY = "BDT"
DEFAULT_TAX_RATE = 0.0  # 0% VAT (customizable)
TAX_RATE = 0.0  # Alias for DEFAULT_TAX_RATE
ENABLE_TAX = False

# Business Settings
SHOP_NAME = "SmartShop"
SHOP_ADDRESS = "Sylhet, Bangladesh"
SHOP_PHONE = "+880-1XXX-XXXXXX"
SHOP_EMAIL = "info@smartshop.com"

# ================================
# SMS GATEWAY CONFIGURATION
# ================================
SMS_ENABLED = os.getenv('SMS_ENABLED', 'False').lower() == 'true'
SMS_PROVIDER = os.getenv('SMS_PROVIDER', 'twilio')
SMS_API_KEY = os.getenv('SMS_API_KEY', '')
SMS_API_SECRET = os.getenv('SMS_API_SECRET', '')
SMS_SENDER_ID = os.getenv('SMS_SENDER_ID', 'SmartShop')

# ================================
# PAYMENT GATEWAY CONFIGURATION (SECURE)
# ================================
PAYMENT_GATEWAY_ENABLED = os.getenv('PAYMENT_GATEWAY_ENABLED', 'False').lower() == 'true'

# bKash Config
BKASH_ENABLED = os.getenv('BKASH_ENABLED', 'False').lower() == 'true'
BKASH_APP_KEY = os.getenv('BKASH_APP_KEY', '')
BKASH_APP_SECRET = os.getenv('BKASH_APP_SECRET', '')
BKASH_USERNAME = os.getenv('BKASH_USERNAME', '')
BKASH_PASSWORD = os.getenv('BKASH_PASSWORD', '')
BKASH_BASE_URL = os.getenv('BKASH_API_URL', 'https://checkout.sandbox.bkash.com')

# Nagad Config
NAGAD_ENABLED = os.getenv('NAGAD_ENABLED', 'False').lower() == 'true'
NAGAD_MERCHANT_ID = os.getenv('NAGAD_MERCHANT_ID', '')
NAGAD_MERCHANT_KEY = os.getenv('NAGAD_MERCHANT_KEY', '')
NAGAD_API_URL = os.getenv('NAGAD_API_URL', 'https://api.sandbox.nagadpay.com/')

# Rocket Config
ROCKET_ENABLED = os.getenv('ROCKET_ENABLED', 'False').lower() == 'true'
ROCKET_MERCHANT_ID = os.getenv('ROCKET_MERCHANT_ID', '')
ROCKET_API_KEY = os.getenv('ROCKET_API_KEY', '')
ROCKET_API_URL = os.getenv('ROCKET_API_URL', 'https://sandbox.mobilerecharge.mmonline.mobi/')

# Stripe Config
STRIPE_ENABLED = os.getenv('STRIPE_ENABLED', 'False').lower() == 'true'
STRIPE_API_KEY = os.getenv('STRIPE_API_KEY', '')
STRIPE_API_SECRET = os.getenv('STRIPE_API_SECRET', '')
STRIPE_WEBHOOK_SECRET = os.getenv('STRIPE_WEBHOOK_SECRET', '')

# ================================
# AI CONFIGURATION
# ================================
AI_ENABLED = False
AI_PROVIDER = "openai"  # openai/custom
AI_API_KEY = os.getenv('AI_API_KEY', '')
AI_MODEL = "gpt-3.5-turbo"

# ================================
# CLOUD SYNC CONFIGURATION
# ================================
CLOUD_SYNC_ENABLED = os.getenv('CLOUD_SYNC_ENABLED', 'False').lower() == 'true'
CLOUD_PROVIDER = "aws"  # aws/custom
CLOUD_BUCKET_NAME = os.getenv('AWS_S3_BUCKET', '')
CLOUD_REGION = os.getenv('AWS_REGION', 'ap-south-1')
AWS_ACCESS_KEY_ID = os.getenv('AWS_ACCESS_KEY_ID', '')
AWS_SECRET_ACCESS_KEY = os.getenv('AWS_SECRET_ACCESS_KEY', '')

# ================================
# API CONFIGURATION
# ================================
API_ENABLED = True
API_HOST = os.getenv('API_HOST', '0.0.0.0')
API_PORT = int(os.getenv('API_PORT', '5000'))
API_CORS_ORIGINS = os.getenv('API_CORS_ORIGINS', 'http://localhost:3000,http://localhost:8080').split(',')
API_RATE_LIMIT = int(os.getenv('API_RATE_LIMIT', '100'))

# Loyalty Program
LOYALTY_ENABLED = True
POINTS_PER_TAKA = 1  # 1 point per 1 BDT
POINTS_REDEMPTION_RATE = 1  # 1 point = 1 BDT

# Inventory Alerts
LOW_STOCK_ALERT = 10
OUT_OF_STOCK_ALERT = 0
STOCK_EXPIRY_ALERT_DAYS = 30

# Reporting
REPORT_DEFAULT_FORMAT = "pdf"  # pdf/excel
REPORT_LOGO_PATH = ASSETS_DIR / "images" / "logo.png"

# Printer Configuration
THERMAL_PRINTER_ENABLED = True
PRINTER_NAME = "Default"
PAPER_WIDTH = 80  # mm
AUTO_PRINT_INVOICE = False

# ================================
# EMAIL CONFIGURATION
# ================================
EMAIL_ENABLED = os.getenv('EMAIL_ENABLED', 'False').lower() == 'true'
SMTP_HOST = os.getenv('EMAIL_SMTP_HOST', 'smtp.gmail.com')
SMTP_PORT = int(os.getenv('EMAIL_SMTP_PORT', '587'))
SMTP_USER = os.getenv('EMAIL_USERNAME', '')
SMTP_PASSWORD = os.getenv('EMAIL_PASSWORD', '')
EMAIL_FROM_ADDRESS = os.getenv('EMAIL_FROM_ADDRESS', 'noreply@smartshop.local')

# ================================
# BACKUP CONFIGURATION
# ================================
BACKUP_ENABLED = auto_backup_enabled = os.getenv('BACKUP_ENABLED', 'True').lower() == 'true'
BACKUP_DIR = DATABASE_BACKUP_DIR
BACKUP_PATH = DATABASE_BACKUP_DIR  # Alias for compatibility
AUTO_BACKUP_TIME = "02:00"  # 2 AM
BACKUP_RETENTION_DAYS = int(os.getenv('BACKUP_RETENTION_DAYS', '30'))
BACKUP_RETENTION_COUNT = int(os.getenv('BACKUP_RETENTION_COUNT', '30'))
# How often (seconds) the daily-backup scheduler thread wakes to check
# whether a backup is due. The POS main thread is never blocked.
BACKUP_CHECK_INTERVAL_SECONDS = int(os.getenv('BACKUP_CHECK_INTERVAL_SECONDS', '300'))
BACKUP_DAILY_TIME = AUTO_BACKUP_TIME  # Alias for compatibility
BACKUP_COMPRESS = os.getenv('BACKUP_COMPRESS', 'True').lower() == 'true'

# Warranty Configuration
DEFAULT_WARRANTY_DAYS = 365
WARRANTY_ENABLED = True

# Service Module
SERVICE_ENABLED = True
SERVICE_CHARGES_ENABLED = True

# Feature Flags (Environment-based)
FEATURES = {
    "quotation": True,
    "warranty": os.getenv('FEATURE_WARRANTY_ENABLED', 'True').lower() == 'true',
    "loyalty": os.getenv('FEATURE_LOYALTY_ENABLED', 'True').lower() == 'true',
    "service": True,
    "expense": True,
    "sms": os.getenv('FEATURE_SMS_ENABLED', 'False').lower() == 'true',
    "ai": os.getenv('FEATURE_AI_ENABLED', 'False').lower() == 'true',
    "cloud_sync": CLOUD_SYNC_ENABLED,
    "mobile_app": True,
    "web_dashboard": True,
    "online_orders": os.getenv('FEATURE_ONLINE_ORDERS_ENABLED', 'False').lower() == 'true',
    "payment_gateway": True,
    "multi_branch": False,
    "multi_currency": False,
}

# Logging Configuration
LOG_FILE = LOGS_DIR / os.getenv('LOG_FILE_PATH', 'app.log')
ERROR_LOG_FILE = LOGS_DIR / os.getenv('LOG_ERROR_FILE_PATH', 'error.log')
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_MAX_BYTES = int(os.getenv('LOG_MAX_BYTES', '10485760'))  # 10MB
LOG_BACKUP_COUNT = int(os.getenv('LOG_BACKUP_COUNT', '10'))

# Pagination
ITEMS_PER_PAGE = 50
MAX_SEARCH_RESULTS = 100

# Date & Time Format
DATE_FORMAT = "%Y-%m-%d"
TIME_FORMAT = "%H:%M:%S"
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DISPLAY_DATE_FORMAT = os.getenv('UI_DATE_FORMAT', "%d/%m/%Y")

# Localization
DEFAULT_LANGUAGE = "bn"  # bn=Bangla, en=English
SUPPORTED_LANGUAGES = ["bn", "en"]

# ================================
# UTILITY FUNCTIONS
# ================================

def ensure_directories():
    """সকল প্রয়োজনীয় ডিরেক্টরি তৈরি করুন"""
    directories = [
        LOGS_DIR,
        CONFIG_DIR,
        DATABASE_BACKUP_DIR,
        ASSETS_DIR / "images",
        ASSETS_DIR / "icons",
        ASSETS_DIR / "fonts",
        ASSETS_DIR / "templates",
    ]
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)

def get_setting(key, default=None):
    """সেটিং ভ্যালু পান (Safe getter)"""
    return globals().get(key, default)

def get_database_url():
    """ডাটাবেস URL পান"""
    return DATABASE_URI

def is_production():
    """Production environment চেক করুন"""
    return ENVIRONMENT == 'production'

def is_debug():
    """Debug mode চেক করুন"""
    return DEBUG_MODE and not is_production()

# Initialize directories on import
ensure_directories()

# Security validation on startup
if DEBUG_MODE and ENVIRONMENT == 'production':
    import logging
    logging.warning("⚠️  WARNING: DEBUG_MODE is enabled in production!")
