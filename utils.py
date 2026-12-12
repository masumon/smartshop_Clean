"""
SmartShop POS - Utility Functions
সকল মডিউলের জন্য কমন ফাংশন
"""
import os
import re
import hashlib
import random
import string
import logging
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import settings

try:  # Decimal money foundation (core/money.py); utils keeps its legacy API.
    from core.money import quantize_bdt, sum_money, to_decimal
except Exception:  # pragma: no cover - core package unavailable
    def to_decimal(value, default=None):
        if value is None or (isinstance(value, str) and not value.strip()):
            return Decimal("0") if default is None else default
        result = value if isinstance(value, Decimal) else Decimal(str(value).replace(",", ""))
        if not result.is_finite():
            raise ValueError(f"Invalid money value: {value!r}")
        return result

    def quantize_bdt(value):
        return to_decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def sum_money(values):
        return quantize_bdt(sum((to_decimal(v) for v in values or []), Decimal("0")))

logger = logging.getLogger(__name__)

# ==================== Date & Time ====================

def get_current_datetime():
    """বর্তমান তারিখ এবং সময় পান"""
    return datetime.now().strftime(settings.DATETIME_FORMAT)

def get_current_date():
    """বর্তমান তারিখ পান"""
    return datetime.now().strftime(settings.DATE_FORMAT)

def get_current_time():
    """বর্তমান সময় পান"""
    return datetime.now().strftime(settings.TIME_FORMAT)

def format_date(date_str, input_format=None, output_format=None):
    """তারিখ ফরম্যাট করুন"""
    if not date_str:
        return ""
    
    input_fmt = input_format or settings.DATE_FORMAT
    output_fmt = output_format or settings.DISPLAY_DATE_FORMAT
    
    try:
        date_obj = datetime.strptime(date_str, input_fmt)
        return date_obj.strftime(output_fmt)
    except:
        return date_str

def add_days(date_str, days):
    """তারিখে দিন যোগ করুন"""
    try:
        date_obj = datetime.strptime(date_str, settings.DATE_FORMAT)
        new_date = date_obj + timedelta(days=days)
        return new_date.strftime(settings.DATE_FORMAT)
    except:
        return date_str

# ==================== String Operations ====================

def generate_unique_id(prefix="", length=8):
    """Unique ID তৈরি করুন"""
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    random_str = ''.join(random.choices(string.digits, k=length-len(timestamp)))
    return f"{prefix}{timestamp}{random_str}"

def generate_invoice_no():
    """Invoice নম্বর তৈরি করুন.

    Step 5: the old form was only a 1-second timestamp
    (``generate_unique_id(length=6)`` adds no random part when the
    timestamp is already 14 chars), so two sales in the same second
    collided on the sales.invoice_no UNIQUE constraint. A 6-digit random
    suffix makes a same-second collision ~1-in-a-million; the sale insert
    still retries on a UNIQUE collision, so uniqueness never depends on
    luck alone.
    """
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    random_str = ''.join(random.choices(string.digits, k=6))
    return f"INV-{timestamp}{random_str}"

def generate_quotation_no():
    """Quotation নম্বর তৈরি করুন"""
    return f"QUO-{generate_unique_id(length=6)}"

def generate_service_no():
    """Service নম্বর তৈরি করুন"""
    return f"SRV-{generate_unique_id(length=6)}"

def generate_warranty_no():
    """Warranty নম্বর তৈরি করুন"""
    return f"WAR-{generate_unique_id(length=6)}"

def generate_expense_no():
    """Expense নম্বর তৈরি করুন"""
    return f"EXP-{generate_unique_id(length=6)}"

def generate_order_no():
    """Order নম্বর তৈরি করুন"""
    return f"ORD-{generate_unique_id(length=6)}"

def sanitize_string(text):
    """String স্যানিটাইজ করুন"""
    if not text:
        return ""
    return re.sub(r'[^\w\s-]', '', str(text)).strip()

def truncate_string(text, max_length=50):
    """String ট্রাঙ্কেট করুন"""
    if not text:
        return ""
    text = str(text)
    return text[:max_length] + "..." if len(text) > max_length else text

# ==================== Number Operations ====================

def format_currency(amount, symbol=None):
    """টাকা ফরম্যাট করুন (Decimal, BDT 2dp HALF_UP; legacy string shape)"""
    symbol = symbol or settings.DEFAULT_CURRENCY
    try:
        return f"{symbol} {quantize_bdt(amount):,.2f}"
    except Exception:
        return f"{symbol} 0.00"

def parse_currency(amount_str):
    """Currency string পার্স করুন (legacy float return; Decimal underneath).

    Accepts ৳/Tk/BDT, commas and Bengali digits; a leading minus is kept.
    Unparseable input returns 0.0, as before.
    """
    if amount_str is None or (isinstance(amount_str, str) and not amount_str.strip()):
        return 0.0
    try:
        return float(quantize_bdt(to_decimal(amount_str)))
    except Exception:
        return 0.0

def parse_currency_decimal(amount_str):
    """Like parse_currency but returns the exact quantized Decimal."""
    return quantize_bdt(to_decimal(amount_str))

def calculate_percentage(amount, percentage):
    """শতাংশ হিসাব করুন (exact Decimal math, legacy float return, unquantized)"""
    try:
        return float(to_decimal(amount) * to_decimal(percentage) / Decimal("100"))
    except Exception:
        return 0.0

def round_amount(amount, decimals=2):
    """Amount রাউন্ড করুন (Decimal HALF_UP instead of float round-half-even)"""
    try:
        quantum = Decimal("1").scaleb(-int(decimals))
        return float(to_decimal(amount).quantize(quantum, rounding=ROUND_HALF_UP))
    except Exception:
        return 0.0

# ==================== Validation ====================

def validate_email(email):
    """Email validation"""
    if not email:
        return False
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))

def validate_phone(phone):
    """Phone validation (Bangladesh)"""
    if not phone:
        return False
    # Bangladesh phone: 11 digits, starts with 01
    pattern = r'^01[3-9]\d{8}$'
    cleaned = re.sub(r'[^\d]', '', phone)
    return bool(re.match(pattern, cleaned))

def validate_barcode(barcode):
    """Barcode validation"""
    if not barcode:
        return False
    # Allow alphanumeric, hyphens, and underscores
    pattern = r'^[A-Za-z0-9_-]{4,20}$'
    return bool(re.match(pattern, barcode))

# ==================== Password & Security ====================

def hash_password(password):
    """
    Password hash করুন (bcrypt এর সাথে - NO fallback to weak SHA256)
    SECURITY: bcrypt mandatory করা হয়েছে
    """
    import bcrypt
    import settings

    try:
        # Use configurable bcrypt rounds from settings (default 12)
        rounds = settings.BCRYPT_ROUNDS
        salt = bcrypt.gensalt(rounds=rounds)
        return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')
    except ImportError:
        logger.error("❌ CRITICAL: bcrypt not installed! Install with: pip install bcrypt")
        raise ImportError("bcrypt is required for password hashing. Install it with: pip install bcrypt")
    except Exception as e:
        logger.error(f"❌ Password hashing failed: {e}")
        raise

def verify_password(password, hashed):
    """
    Password verify করুন (bcrypt এর সাথে - NO fallback)
    SECURITY: bcrypt mandatory করা হয়েছে
    """
    import bcrypt

    try:
        if not isinstance(hashed, bytes):
            hashed = hashed.encode('utf-8')
        return bcrypt.checkpw(password.encode('utf-8'), hashed)
    except ImportError:
        logger.error("❌ CRITICAL: bcrypt not installed!")
        raise ImportError("bcrypt is required for password verification. Install it with: pip install bcrypt")
    except Exception as e:
        logger.error(f"❌ Password verification failed: {e}")
        return False

def generate_random_password(length=8):
    """Random password তৈরি করুন"""
    characters = string.ascii_letters + string.digits + "!@#$%"
    return ''.join(random.choices(characters, k=length))

# ==================== File Operations ====================

def get_file_size(file_path):
    """File size পান (human readable)"""
    try:
        size = os.path.getsize(file_path)
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size < 1024.0:
                return f"{size:.2f} {unit}"
            size /= 1024.0
        return f"{size:.2f} TB"
    except:
        return "0 B"

def ensure_directory(directory):
    """Directory তৈরি করুন যদি না থাকে"""
    Path(directory).mkdir(parents=True, exist_ok=True)

def safe_filename(filename):
    """Safe filename তৈরি করুন"""
    return re.sub(r'[^\w\s.-]', '', filename).strip()

# ==================== Data Formatting ====================

def dict_to_row(data_dict):
    """Dictionary কে database row এ convert করুন"""
    if not data_dict:
        return {}
    return {k: v for k, v in data_dict.items() if v is not None}

def row_to_dict(row):
    """Database row কে dictionary তে convert করুন"""
    if not row:
        return {}
    return dict(row)

def rows_to_list(rows):
    """Database rows কে list of dictionaries তে convert করুন"""
    return [row_to_dict(row) for row in rows] if rows else []

# ==================== Input Validation ====================

def validate_required(value, field_name):
    """
    Required field validation

    Args:
        value: ইনপুট ভ্যালু
        field_name: ফিল্ড নাম (error message এর জন্য)

    Returns:
        True যদি ভ্যালিড, error message যদি invalid
    """
    if not value or (isinstance(value, str) and not value.strip()):
        return f"{field_name} is required"
    return True


def validate_customer_input(name, phone, email='', address=''):
    """
    Customer input validation

    Args:
        name: কাস্টমার নাম
        phone: ফোন নম্বর
        email: ইমেইল (optional)
        address: ঠিকানা (optional)

    Returns:
        True যদি ভ্যালিড, error message যদি invalid
    """
    # Name validation
    name_check = validate_required(name, "Customer name")
    if name_check != True:
        return name_check

    if len(name) < 2 or len(name) > 100:
        return "Customer name must be 2-100 characters"

    # Phone validation
    phone_check = validate_required(phone, "Phone number")
    if phone_check != True:
        return phone_check

    if not validate_phone(phone):
        return f"Invalid phone number: {phone}"

    # Email validation (if provided)
    if email and not validate_email(email):
        return f"Invalid email: {email}"

    return True


def validate_product_input(name, price, quantity=1, barcode=''):
    """
    Product input validation

    Args:
        name: পণ্যের নাম
        price: দাম
        quantity: পরিমাণ
        barcode: বারকোড (optional)

    Returns:
        True যদি ভ্যালিড, error message যদি invalid
    """
    # Name validation
    name_check = validate_required(name, "Product name")
    if name_check != True:
        return name_check

    if len(name) < 2 or len(name) > 200:
        return "Product name must be 2-200 characters"

    # Price validation (Decimal: rejects nan/inf)
    try:
        price = to_decimal(price)
        if price < 0:
            return "Price cannot be negative"
    except (ValueError, TypeError, ArithmeticError):
        return "Invalid price format"

    # Quantity validation
    try:
        quantity = int(quantity)
        if quantity < 0:
            return "Quantity cannot be negative"
    except (ValueError, TypeError):
        return "Invalid quantity format"

    # Barcode validation (if provided)
    if barcode and not validate_barcode(barcode):
        return f"Invalid barcode: {barcode}"

    return True


def validate_sale_input(customer_id, items):
    """
    Sale input validation

    Args:
        customer_id: কাস্টমার ID
        items: বিক্রয়ের items (list)

    Returns:
        True যদি ভ্যালিড, error message যদি invalid
    """
    # Customer validation
    if not customer_id:
        return "Customer is required"

    try:
        customer_id = int(customer_id)
        if customer_id < 1:
            return "Invalid customer ID"
    except (ValueError, TypeError):
        return "Invalid customer ID format"

    # Items validation
    if not items or len(items) == 0:
        return "Sale must contain at least one item"

    return True


def validate_password(password):
    """
    Password policy validation

    Requirements:
    - Minimum 8 characters
    - At least one uppercase letter
    - At least one lowercase letter
    - At least one digit
    - At least one special character

    Args:
        password: পাসওয়ার্ড

    Returns:
        True যদি ভ্যালিড, error message যদি invalid
    """
    if len(password) < 8:
        return "Password must be at least 8 characters long"

    if not re.search(r'[A-Z]', password):
        return "Password must contain at least one uppercase letter"

    if not re.search(r'[a-z]', password):
        return "Password must contain at least one lowercase letter"

    if not re.search(r'\d', password):
        return "Password must contain at least one digit"

    if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
        return "Password must contain at least one special character"

    return True


def validate_amount(amount, min_value=0, max_value=None):
    """
    Amount validation

    Args:
        amount: পরিমাণ
        min_value: সর্বনিম্ন মান
        max_value: সর্বাধিক মান

    Returns:
        True যদি ভ্যালিড, error message যদি invalid
    """
    try:
        amount = to_decimal(amount)
        min_value = to_decimal(min_value)
        max_value = None if max_value is None else to_decimal(max_value)
    except (ValueError, TypeError, ArithmeticError):
        return "Invalid amount format"

    if amount < min_value:
        return f"Amount must be at least {min_value}"

    if max_value is not None and amount > max_value:
        return f"Amount cannot exceed {max_value}"

    return True


def validate_username(username):
    """
    Username validation

    Requirements:
    - 3-20 characters
    - Only alphanumeric and underscore
    - Must start with letter

    Args:
        username: ইউজারনেম

    Returns:
        True যদি ভ্যালিড, error message যদি invalid
    """
    if len(username) < 3 or len(username) > 20:
        return "Username must be 3-20 characters"

    if not re.match(r'^[a-zA-Z][a-zA-Z0-9_]*$', username):
        return "Username must start with a letter and contain only letters, numbers, and underscores"

    return True

# ==================== Bengali Number Conversion ====================

def en_to_bn_number(number):
    """English number কে Bengali তে convert করুন"""
    en_digits = "0123456789"
    bn_digits = "০১২৩৪৫৬৭৮৯"
    trans_table = str.maketrans(en_digits, bn_digits)
    return str(number).translate(trans_table)

def bn_to_en_number(number):
    """Bengali number কে English এ convert করুন"""
    bn_digits = "০১২৩৪৫৬৭৮৯"
    en_digits = "0123456789"
    trans_table = str.maketrans(bn_digits, en_digits)
    return str(number).translate(trans_table)

# ==================== Logging ====================

def setup_logging():
    """Logging কনফিগার করুন"""
    ensure_directory(settings.LOGS_DIR)
    
    logging.basicConfig(
        level=getattr(logging, settings.LOG_LEVEL),
        format=settings.LOG_FORMAT,
        handlers=[
            logging.FileHandler(settings.LOG_FILE),
            logging.FileHandler(settings.ERROR_LOG_FILE),
            logging.StreamHandler()
        ]
    )

def log_error(error, context=""):
    """Error log করুন"""
    logger.error(f"{context}: {str(error)}")

def log_info(message):
    """Info log করুন"""
    logger.info(message)

# ==================== Success/Error Messages ====================

class Messages:
    """Standard messages"""
    
    # Success Messages
    SUCCESS_LOGIN = "সফলভাবে লগইন হয়েছে"
    SUCCESS_LOGOUT = "সফলভাবে লগআউট হয়েছে"
    SUCCESS_SAVE = "সফলভাবে সংরক্ষণ হয়েছে"
    SUCCESS_UPDATE = "সফলভাবে আপডেট হয়েছে"
    SUCCESS_DELETE = "সফলভাবে মুছে ফেলা হয়েছে"
    SUCCESS_SALE = "বিক্রয় সফল হয়েছে"
    SUCCESS_PAYMENT = "পেমেন্ট সফল হয়েছে"
    
    # Error Messages
    ERROR_LOGIN = "লগইন ব্যর্থ হয়েছে"
    ERROR_INVALID_CREDENTIALS = "ভুল ইউজারনেম বা পাসওয়ার্ড"
    ERROR_SAVE = "সংরক্ষণ ব্যর্থ হয়েছে"
    ERROR_UPDATE = "আপডেট ব্যর্থ হয়েছে"
    ERROR_DELETE = "মুছে ফেলা ব্যর্থ হয়েছে"
    ERROR_REQUIRED_FIELDS = "প্রয়োজনীয় ফিল্ড পূরণ করুন"
    ERROR_INVALID_DATA = "ডাটা সঠিক নয়"
    ERROR_DATABASE = "ডাটাবেস এরর"
    ERROR_PERMISSION = "আপনার অনুমতি নেই"
    ERROR_LOW_STOCK = "পর্যাপ্ত স্টক নেই"
    ERROR_DUPLICATE = "এই তথ্য ইতিমধ্যে আছে"

# Initialize logging on import
setup_logging()
