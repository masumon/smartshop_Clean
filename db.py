"""
SmartShop POS - Database Manager
SQLite ডাটাবেস কানেকশন এবং ম্যানেজমেন্ট
"""
import sqlite3
import logging
import logging.handlers
import threading
from datetime import datetime
from pathlib import Path
from contextlib import contextmanager
import settings

# Configure logging before any database operations
logger = logging.getLogger(__name__)

# Setup file handler for database logs (ensure log directory exists)
try:
    settings.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    file_handler = logging.handlers.RotatingFileHandler(
        settings.LOG_FILE,
        maxBytes=settings.LOG_MAX_BYTES,
        backupCount=settings.LOG_BACKUP_COUNT
    )
    file_handler.setFormatter(logging.Formatter(settings.LOG_FORMAT))
    logger.addHandler(file_handler)
except Exception as e:
    # Fallback if logging setup fails
    print(f"Warning: Could not setup file logging: {e}")

class DatabaseManager:
    """ডাটাবেস ম্যানেজমেন্ট ক্লাস"""

    def __init__(self, db_path=None):
        self.db_path = db_path or settings.DATABASE_PATH
        self.connection = None
        self._lock = threading.RLock()
        self.init_database()

    def get_connection(self):
        """ডাটাবেস কানেকশন পান (Thread-safe)"""
        with self._lock:
            if self.connection is None:
                self.connection = sqlite3.connect(
                    str(self.db_path),
                    check_same_thread=False,
                    timeout=30.0
                )
                self.connection.row_factory = sqlite3.Row
                # Enable foreign key constraints
                self.connection.execute("PRAGMA foreign_keys = ON")
            return self.connection
    
    @contextmanager
    def get_cursor(self):
        """Context manager দিয়ে cursor পান"""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            yield cursor
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            cursor.close()
    
    def execute(self, query, params=None):
        """SQL query এক্সিকিউট করুন"""
        with self.get_cursor() as cursor:
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            return cursor.lastrowid

    def execute_many(self, query, params_list):
        """একাধিক query এক্সিকিউট করুন"""
        with self.get_cursor() as cursor:
            cursor.executemany(query, params_list)
            return cursor.rowcount
    
    def fetch_one(self, query, params=None):
        """একটি row ফেচ করুন"""
        with self.get_cursor() as cursor:
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            row = cursor.fetchone()
            # Convert sqlite3.Row to dict
            return dict(row) if row else None
    
    def fetch_all(self, query, params=None):
        """সকল rows ফেচ করুন"""
        with self.get_cursor() as cursor:
            if params:
                cursor.execute(query, params)
            else:
                cursor.execute(query)
            rows = cursor.fetchall()
            # Convert sqlite3.Row objects to dicts
            return [dict(row) for row in rows] if rows else []
    
    def init_database(self):
        """ডাটাবেস টেবিল তৈরি করুন"""
        # Ensure database directory exists
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        with self.get_cursor() as cursor:
            # Roles Table (must be created BEFORE users)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS roles (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    description TEXT,
                    permissions TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Users Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    email TEXT,
                    phone TEXT,
                    role_id INTEGER,
                    is_active INTEGER DEFAULT 1,
                    password_changed_at TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (role_id) REFERENCES roles(id)
                )
            """)

            # Migration: Add password_changed_at column if it doesn't exist
            try:
                cursor.execute("SELECT password_changed_at FROM users LIMIT 1")
            except Exception:
                # Column doesn't exist - add it
                try:
                    cursor.execute("ALTER TABLE users ADD COLUMN password_changed_at TEXT")
                    logger.info("✓ Added password_changed_at column to users table")
                except Exception as e:
                    logger.warning(f"Could not add password_changed_at column: {e}")
            
            # Products Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    barcode TEXT UNIQUE,
                    name TEXT NOT NULL,
                    category TEXT,
                    brand TEXT,
                    unit TEXT DEFAULT 'pcs',
                    purchase_price REAL DEFAULT 0,
                    sale_price REAL NOT NULL,
                    stock_quantity INTEGER DEFAULT 0,
                    low_stock_alert INTEGER DEFAULT 10,
                    description TEXT,
                    warranty_days INTEGER DEFAULT 0,
                    is_active INTEGER DEFAULT 1,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Sales Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sales (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    invoice_no TEXT UNIQUE NOT NULL,
                    customer_id INTEGER,
                    user_id INTEGER NOT NULL,
                    total_amount REAL NOT NULL,
                    discount REAL DEFAULT 0,
                    tax REAL DEFAULT 0,
                    paid_amount REAL DEFAULT 0,
                    due_amount REAL DEFAULT 0,
                    payment_method TEXT,
                    status TEXT DEFAULT 'completed',
                    notes TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (customer_id) REFERENCES customers(id),
                    FOREIGN KEY (user_id) REFERENCES users(id)
                )
            """)
            
            # Sale Items Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sale_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sale_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    quantity INTEGER NOT NULL,
                    unit_price REAL NOT NULL,
                    total_price REAL NOT NULL,
                    discount REAL DEFAULT 0,
                    FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
                    FOREIGN KEY (product_id) REFERENCES products(id)
                )
            """)
            
            # Customer Groups Table (must be created BEFORE customers)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS customer_groups (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    discount_percent REAL DEFAULT 0,
                    description TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Customers Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS customers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    phone TEXT UNIQUE NOT NULL,
                    email TEXT,
                    address TEXT,
                    customer_group_id INTEGER,
                    loyalty_points INTEGER DEFAULT 0,
                    total_purchase REAL DEFAULT 0,
                    is_active INTEGER DEFAULT 1,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (customer_group_id) REFERENCES customer_groups(id)
                )
            """)
            
            # Services Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS services (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    service_no TEXT UNIQUE NOT NULL,
                    customer_id INTEGER,
                    product_id INTEGER,
                    issue_description TEXT,
                    service_charges REAL DEFAULT 0,
                    status TEXT DEFAULT 'pending',
                    assigned_to INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    completed_at TEXT,
                    FOREIGN KEY (customer_id) REFERENCES customers(id),
                    FOREIGN KEY (product_id) REFERENCES products(id),
                    FOREIGN KEY (assigned_to) REFERENCES users(id)
                )
            """)
            
            # Quotations Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS quotations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    quotation_no TEXT UNIQUE NOT NULL,
                    customer_id INTEGER,
                    user_id INTEGER NOT NULL,
                    total_amount REAL NOT NULL,
                    discount REAL DEFAULT 0,
                    tax REAL DEFAULT 0,
                    valid_until TEXT,
                    status TEXT DEFAULT 'pending',
                    notes TEXT,
                    converted_to_sale INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (customer_id) REFERENCES customers(id),
                    FOREIGN KEY (user_id) REFERENCES users(id)
                )
            """)
            
            # Quotation Items Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS quotation_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    quotation_id INTEGER NOT NULL,
                    product_id INTEGER NOT NULL,
                    quantity INTEGER NOT NULL,
                    unit_price REAL NOT NULL,
                    total_price REAL NOT NULL,
                    FOREIGN KEY (quotation_id) REFERENCES quotations(id) ON DELETE CASCADE,
                    FOREIGN KEY (product_id) REFERENCES products(id)
                )
            """)
            
            # Warranties Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS warranties (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    warranty_no TEXT UNIQUE NOT NULL,
                    sale_id INTEGER,
                    product_id INTEGER NOT NULL,
                    customer_id INTEGER NOT NULL,
                    warranty_start TEXT,
                    warranty_end TEXT,
                    status TEXT DEFAULT 'active',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (sale_id) REFERENCES sales(id),
                    FOREIGN KEY (product_id) REFERENCES products(id),
                    FOREIGN KEY (customer_id) REFERENCES customers(id)
                )
            """)
            
            # Warranty Claims Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS warranty_claims (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    warranty_id INTEGER NOT NULL,
                    claim_description TEXT,
                    claim_status TEXT DEFAULT 'pending',
                    resolution TEXT,
                    claimed_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    resolved_at TEXT,
                    FOREIGN KEY (warranty_id) REFERENCES warranties(id)
                )
            """)
            
            # Expense Categories Table (must be created BEFORE expenses)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS expense_categories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    description TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Expenses Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS expenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    expense_no TEXT UNIQUE NOT NULL,
                    category_id INTEGER,
                    description TEXT NOT NULL,
                    amount REAL NOT NULL,
                    payment_method TEXT,
                    user_id INTEGER,
                    expense_date TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (category_id) REFERENCES expense_categories(id),
                    FOREIGN KEY (user_id) REFERENCES users(id)
                )
            """)
            
            # SMS Logs Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sms_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    phone TEXT NOT NULL,
                    message TEXT NOT NULL,
                    status TEXT DEFAULT 'pending',
                    sent_at TEXT,
                    error_message TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Backup Logs Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS backup_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    backup_file TEXT NOT NULL,
                    backup_size INTEGER,
                    status TEXT DEFAULT 'success',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # Online Orders Table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS online_orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_no TEXT UNIQUE NOT NULL,
                    customer_id INTEGER,
                    total_amount REAL NOT NULL,
                    delivery_address TEXT,
                    delivery_status TEXT DEFAULT 'pending',
                    payment_status TEXT DEFAULT 'pending',
                    tracking_id TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    delivered_at TEXT,
                    FOREIGN KEY (customer_id) REFERENCES customers(id)
                )
            """)
            
            # Additional tables used by sync/payment/notification systems
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sales_summary (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT,
                    total_sales REAL,
                    total_discount REAL,
                    payment_method TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS payment_transactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sale_id INTEGER,
                    payment_method TEXT,
                    amount REAL,
                    transaction_id TEXT,
                    status TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    type TEXT,
                    title TEXT,
                    message TEXT,
                    status TEXT DEFAULT 'pending',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS notification_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_id INTEGER,
                    type TEXT,
                    content TEXT,
                    recipient TEXT,
                    status TEXT DEFAULT 'pending',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS cloud_sync_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    data_type TEXT,
                    data_json TEXT,
                    status TEXT DEFAULT 'pending',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS backup_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    data_type TEXT,
                    status TEXT DEFAULT 'pending',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS loyalty_members (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    customer_id INTEGER UNIQUE,
                    total_points INTEGER DEFAULT 0,
                    joined_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)

            # Insert default admin user and role
            self._insert_default_data(cursor)
    
    def _insert_default_data(self, cursor):
        """ডিফল্ট ডাটা ইনসার্ট করুন (Environment-based)"""
        import os
        from utils import hash_password

        # Default Admin Role
        cursor.execute("""
            INSERT OR IGNORE INTO roles (id, name, description, permissions)
            VALUES (1, 'Admin', 'Full System Access', 'all')
        """)

        # Check if admin user already exists
        cursor.execute("SELECT id FROM users WHERE username = 'admin'")
        if not cursor.fetchone():
            # Load admin password from environment variable (SECURITY: Don't hardcode)
            admin_password = os.getenv('ADMIN_PASSWORD', 'Change@123456')
            admin_username = os.getenv('ADMIN_USERNAME', 'admin')
            admin_email = os.getenv('ADMIN_EMAIL', 'admin@smartshop.local')

            hashed_password = hash_password(admin_password)
            cursor.execute("""
                INSERT INTO users (id, username, password, email, full_name, role_id, is_active)
                VALUES (1, ?, ?, ?, 'Administrator', 1, 1)
            """, (admin_username, hashed_password, admin_email))

            logger.info("✓ Default admin user created successfully")
        
        # Default Customer Groups
        cursor.execute("""
            INSERT OR IGNORE INTO customer_groups (name, discount_percent)
            VALUES ('Regular', 0), ('VIP', 5), ('Wholesale', 10)
        """)
        
        # Default Expense Categories
        cursor.execute("""
            INSERT OR IGNORE INTO expense_categories (name, description)
            VALUES 
                ('Rent', 'Monthly shop rent'),
                ('Utilities', 'Electricity, Water, Internet'),
                ('Salary', 'Employee salaries'),
                ('Marketing', 'Advertisement and promotion'),
                ('Maintenance', 'Equipment and shop maintenance'),
                ('Other', 'Miscellaneous expenses')
        """)
    
    def close(self):
        """ডাটাবেস কানেকশন বন্ধ করুন (Thread-safe)"""
        with self._lock:
            if self.connection:
                try:
                    self.connection.close()
                    logger.info("Database connection closed")
                except Exception as e:
                    logger.error(f"Error closing database: {e}")
                finally:
                    self.connection = None

    def vacuum(self):
        """ডাটাবেস অপটিমাইজ করুন"""
        try:
            with self._lock:
                conn = self.get_connection()
                conn.execute("VACUUM")
                logger.info("Database vacuumed successfully")
        except Exception as e:
            logger.error(f"Error vacuuming database: {e}")

# ================================
# Dependency Injection Integration
# ================================

# Legacy support - for backward compatibility
# New code should use DI container
_legacy_db_instance = None

def get_db():
    """
    Global database instance পান (Legacy support)

    DEPRECATED: Use DI container instead
    from core.di_container import get_container
    db = get_container().resolve('database')
    """
    global _legacy_db_instance
    if _legacy_db_instance is None:
        _legacy_db_instance = DatabaseManager()
    return _legacy_db_instance

def get_db_manager():
    """Alias for get_db() - সামঞ্জস্যের জন্য (Legacy)"""
    return get_db()
