"""
SmartShop POS - Database Manager
SQLite ডাটাবেস কানেকশন এবং ম্যানেজমেন্ট

Step 3 DB foundation: WAL + foreign_keys + busy_timeout on every connection,
idempotent migrations (schema_version table + PRAGMA user_version, missing
tables/columns added safely, key lookup indexes), audit_log table, and the
users columns Step 4 auth needs. Money columns stay REAL for compatibility
(no destructive migration); use core.money (Decimal, BDT 2dp) at the
boundary and persist float(quantized) until a future paisa/TEXT migration.
"""
import re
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

# Schema history: 1 = initial tables, 2 = products.barcode_type /
# customers.referral_code + lookup indexes, 3 = audit_log, schema_version,
# users auth columns (must_change_password, failed_login_attempts,
# locked_until, last_login_at) and the full index set, 4 =
# loyalty_transactions ledger (columns match loyalty_module.loyalty
# inserts: customer_id, points, transaction_type, description) + indexes,
# 5 = day_end_closings (Step 5: one row per closed business day; a day can
# only be closed again after a recorded reopen), 6 =
# sale_items.returned_quantity (Step 5 sales returns: how much of each
# line was already returned) + the payment_transactions sale_id index
# (Step 5: due/payment lookups per sale), 7 = service_parts table +
# services.parts_cost/delivered_at/payment_method/paid_at +
# quotations.converted_sale_id (Step 5 quotation/service/warranty/loyalty)
# + lookup indexes for quotations/services/warranties/warranty_claims.
# 8 = stock_movements ledger (Step 5 products/stock: one row per stock
# change — purchase/sale/adjustment/return — with stock before/after,
# reason, reference and actor) + a trigger backstop that refuses any
# UPDATE that would drive products.stock_quantity below zero.
# Migrations are idempotent: init_database() may run any number of times
# on any older file.
CURRENT_SCHEMA_VERSION = 8

# Loyalty ledger: one row per earn/redeem, written in the same transaction
# as the customers.loyalty_points update (see loyalty_module.loyalty).
# Shared by the fresh-schema path and _apply_migrations so both create
# exactly the same table on new and legacy database files.
_LOYALTY_TRANSACTIONS_SQL = """
    CREATE TABLE IF NOT EXISTS loyalty_transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL,
        points INTEGER NOT NULL,
        transaction_type TEXT NOT NULL,
        description TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (customer_id) REFERENCES customers(id)
    )
"""

# Day-end closings (Step 5): one row per business day. closing_date is
# UNIQUE so a day cannot be closed twice; a closed day must first be
# reopened (status='reopened', audit row) before it can be closed again.
# Totals are a snapshot recomputed from sales/expenses at close time so a
# closing can always be re-checked against the live tables. counted_cash is
# what the cashier physically counted; expected_cash = cash sales received
# that day minus cash expenses; difference = counted - expected.
_DAY_END_CLOSINGS_SQL = """
    CREATE TABLE IF NOT EXISTS day_end_closings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        closing_date TEXT UNIQUE NOT NULL,
        total_sales REAL NOT NULL DEFAULT 0,
        sales_count INTEGER NOT NULL DEFAULT 0,
        cash_sales REAL NOT NULL DEFAULT 0,
        card_sales REAL NOT NULL DEFAULT 0,
        mobile_sales REAL NOT NULL DEFAULT 0,
        other_sales REAL NOT NULL DEFAULT 0,
        due_amount REAL NOT NULL DEFAULT 0,
        total_expenses REAL NOT NULL DEFAULT 0,
        cash_expenses REAL NOT NULL DEFAULT 0,
        expected_cash REAL NOT NULL DEFAULT 0,
        counted_cash REAL NOT NULL,
        difference REAL NOT NULL,
        status TEXT NOT NULL DEFAULT 'closed',
        closed_by INTEGER,
        notes TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        reopened_at TEXT,
        reopened_by INTEGER,
        FOREIGN KEY (closed_by) REFERENCES users(id),
        FOREIGN KEY (reopened_by) REFERENCES users(id)
    )
"""
BUSY_TIMEOUT_MS = 5000

# Service parts (Step 5): one row per part used on a repair job.
# services.parts_cost is the cached sum of these rows (kept in sync by
# service.service in the same transaction as the parts insert). Shared by
# the fresh-schema path and _apply_migrations like the loyalty ledger.
_SERVICE_PARTS_SQL = """
    CREATE TABLE IF NOT EXISTS service_parts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        service_id INTEGER NOT NULL,
        part_name TEXT NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 1,
        unit_cost REAL NOT NULL DEFAULT 0,
        total_cost REAL NOT NULL DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (service_id) REFERENCES services(id) ON DELETE CASCADE
    )
"""

# Stock movements (Step 5 products/stock): one row per stock change.
# quantity is signed (+in / -out); stock_before/stock_after are the
# product's stock around the change so any movement can be re-checked
# against the live products row. movement_type is one of
# purchase/sale/adjustment/return. Shared by the fresh-schema path and
# _apply_migrations like the loyalty ledger.
_STOCK_MOVEMENTS_SQL = """
    CREATE TABLE IF NOT EXISTS stock_movements (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        movement_type TEXT NOT NULL,
        quantity INTEGER NOT NULL,
        stock_before INTEGER NOT NULL,
        stock_after INTEGER NOT NULL,
        unit_cost REAL,
        supplier TEXT,
        reason TEXT,
        reference TEXT,
        user_id INTEGER,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (product_id) REFERENCES products(id),
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
"""

# Backstop trigger (Step 5): no UPDATE may ever drive stock negative.
# Code pre-checks and guarded UPDATEs are the first line of defence; this
# trigger catches every other writer (legacy paths, raw SQL, future code).
# RAISE(ABORT) fails the offending statement so the caller sees the error
# instead of silently storing a negative stock.
_STOCK_NON_NEGATIVE_TRIGGER_SQL = """
    CREATE TRIGGER IF NOT EXISTS trg_products_stock_non_negative
    BEFORE UPDATE OF stock_quantity ON products
    WHEN NEW.stock_quantity < 0
    BEGIN
        SELECT RAISE(ABORT, 'স্টক ঋণাত্মক হতে পারবে না');
    END
"""

# Columns added to pre-existing tables when missing: (table, column, definition).
# Definitions must be ALTER TABLE ... ADD COLUMN safe (constant defaults only).
_MIGRATION_COLUMNS = (
    ("users", "password_changed_at", "TEXT"),
    ("users", "must_change_password", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "failed_login_attempts", "INTEGER NOT NULL DEFAULT 0"),
    ("users", "locked_until", "TEXT"),
    ("users", "last_login_at", "TEXT"),
    ("products", "barcode_type", "TEXT DEFAULT 'EAN13'"),
    ("customers", "referral_code", "TEXT"),
    # Step 6 backup: kind (manual/auto/daily) + failure reason, so
    # get_status() can report honestly instead of inventing success.
    ("backup_logs", "backup_type", "TEXT"),
    ("backup_logs", "error_message", "TEXT"),
    # Step 5 sales returns: how much of each sold line was already
    # returned (partial returns + double-return guard).
    ("sale_items", "returned_quantity", "INTEGER NOT NULL DEFAULT 0"),
    # Step 5 service jobs: cached parts total, delivery timestamp and the
    # payment record for the job (service_payment.py writes these).
    ("services", "parts_cost", "REAL DEFAULT 0"),
    ("services", "delivered_at", "TEXT"),
    ("services", "payment_method", "TEXT"),
    ("services", "paid_at", "TEXT"),
    ("services", "paid_amount", "REAL DEFAULT 0"),
    # Step 5 quotation conversion: the sale a quotation was converted
    # into (NULL until converted; set atomically with the sale itself).
    ("quotations", "converted_sale_id", "INTEGER"),
)

# Key lookup indexes: (index name, table, columns). Created IF NOT EXISTS and
# only when the table/columns exist, so partial legacy files cannot break init.
_MIGRATION_INDEXES = (
    ("idx_products_barcode", "products", ("barcode",)),
    ("idx_products_name", "products", ("name",)),
    ("idx_customers_phone", "customers", ("phone",)),
    ("idx_sales_created_at", "sales", ("created_at",)),
    ("idx_sales_invoice_no", "sales", ("invoice_no",)),
    ("idx_sale_items_sale_id", "sale_items", ("sale_id",)),
    ("idx_sale_items_product_id", "sale_items", ("product_id",)),
    ("idx_users_username", "users", ("username",)),
    ("idx_audit_log_created_at", "audit_log", ("created_at",)),
    ("idx_audit_log_entity", "audit_log", ("entity", "entity_id")),
    ("idx_audit_log_user_id", "audit_log", ("user_id",)),
    ("idx_loyalty_transactions_customer_id", "loyalty_transactions",
     ("customer_id",)),
    ("idx_loyalty_transactions_created_at", "loyalty_transactions",
     ("created_at",)),
    ("idx_loyalty_transactions_type", "loyalty_transactions",
     ("transaction_type",)),
    ("idx_day_end_closings_date", "day_end_closings", ("closing_date",)),
    ("idx_day_end_closings_status", "day_end_closings", ("status",)),
    ("idx_payment_transactions_sale_id", "payment_transactions",
     ("sale_id",)),
    # Step 5 quotation/service/warranty/loyalty lookups.
    ("idx_quotations_customer_id", "quotations", ("customer_id",)),
    ("idx_quotations_status", "quotations", ("status",)),
    ("idx_quotations_valid_until", "quotations", ("valid_until",)),
    ("idx_services_customer_id", "services", ("customer_id",)),
    ("idx_services_status", "services", ("status",)),
    ("idx_service_parts_service_id", "service_parts", ("service_id",)),
    ("idx_warranties_customer_id", "warranties", ("customer_id",)),
    ("idx_warranties_sale_id", "warranties", ("sale_id",)),
    ("idx_warranties_end", "warranties", ("warranty_end",)),
    ("idx_warranty_claims_warranty_id", "warranty_claims",
     ("warranty_id",)),
    # Step 5 stock movements: history per product, newest first.
    ("idx_stock_movements_product_id", "stock_movements",
     ("product_id",)),
    ("idx_stock_movements_created_at", "stock_movements",
     ("created_at",)),
    ("idx_stock_movements_type", "stock_movements",
     ("movement_type",)),
)

_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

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
        self.db_path = Path(db_path) if db_path else Path(settings.DATABASE_PATH)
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
                self._apply_pragmas(self.connection)
            return self.connection

    @staticmethod
    def _apply_pragmas(conn):
        """Per-connection settings; foreign_keys/busy_timeout do not persist
        in the file, so they must be set on every new connection."""
        # WAL is persistent in the file header once set; actually request it
        # and check the result (e.g. :memory: databases report 'memory').
        try:
            row = conn.execute("PRAGMA journal_mode = WAL").fetchone()
            mode = row[0] if row else None
            if mode and str(mode).lower() != "wal":
                logger.warning("journal_mode is %s, not WAL", mode)
        except Exception as e:
            logger.warning(f"Could not enable WAL journal mode: {e}")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        # NORMAL is the safe/fast pairing for WAL.
        conn.execute("PRAGMA synchronous = NORMAL")
    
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
                    must_change_password INTEGER NOT NULL DEFAULT 0,
                    failed_login_attempts INTEGER NOT NULL DEFAULT 0,
                    locked_until TEXT,
                    last_login_at TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (role_id) REFERENCES roles(id)
                )
            """)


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
                    barcode_type TEXT DEFAULT 'EAN13',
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
                    referral_code TEXT,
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
            
            # Backup Logs Table (Step 6: backup_type + error_message so a
            # failed backup keeps its reason and is never shown as success)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS backup_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    backup_file TEXT NOT NULL,
                    backup_size INTEGER,
                    status TEXT DEFAULT 'success',
                    backup_type TEXT,
                    error_message TEXT,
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

            # Loyalty ledger (earn/redeem rows for loyalty_points).
            cursor.execute(_LOYALTY_TRANSACTIONS_SQL)

            # Day-end closings (Step 5: one row per closed business day).
            cursor.execute(_DAY_END_CLOSINGS_SQL)

            # Service parts (Step 5: parts used on a repair job).
            cursor.execute(_SERVICE_PARTS_SQL)

            # Stock movements ledger (Step 5: products/stock).
            cursor.execute(_STOCK_MOVEMENTS_SQL)

            # Non-negative stock backstop trigger (Step 5).
            cursor.execute(_STOCK_NON_NEGATIVE_TRIGGER_SQL)

            # Idempotent Step 3 migrations: schema_version, audit_log,
            # missing columns on legacy tables, lookup indexes.
            self._apply_migrations(cursor)

            # Insert default admin user and role
            self._insert_default_data(cursor)
    
    @staticmethod
    def _table_columns(cursor, table):
        if not _IDENT_RE.match(table):
            return set()
        return {row[1] for row in cursor.execute(f"PRAGMA table_info({table})")}

    def _apply_migrations(self, cursor):
        """Idempotent migrations; safe to run on every startup.

        Adds missing tables/columns/indexes only -- never drops or rewrites
        existing data, and never downgrades a newer schema_version.
        """
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schema_version (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                version INTEGER NOT NULL,
                applied_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Keep in sync with core.audit.AUDIT_TABLE_SQL (no FK on user_id so
        # audit rows survive user deletion).
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                entity TEXT,
                entity_id TEXT,
                details TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Legacy files predate the loyalty ledger; create it here too so
        # _apply_migrations alone upgrades them (indexes below then apply).
        cursor.execute(_LOYALTY_TRANSACTIONS_SQL)
        # Same for the Step 5 day-end closings table.
        cursor.execute(_DAY_END_CLOSINGS_SQL)
        # Same for the Step 5 service-parts table.
        cursor.execute(_SERVICE_PARTS_SQL)
        # Same for the Step 5 stock-movements ledger.
        cursor.execute(_STOCK_MOVEMENTS_SQL)
        # Same for the non-negative stock backstop trigger.
        cursor.execute(_STOCK_NON_NEGATIVE_TRIGGER_SQL)

        for table, column, definition in _MIGRATION_COLUMNS:
            columns = self._table_columns(cursor, table)
            if columns and column not in columns:
                cursor.execute(
                    f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
                )
                logger.info("Migration: added %s.%s", table, column)

        for index_name, table, columns in _MIGRATION_INDEXES:
            existing = self._table_columns(cursor, table)
            if existing and all(col in existing for col in columns):
                cursor.execute(
                    f"CREATE INDEX IF NOT EXISTS {index_name} "
                    f"ON {table}({', '.join(columns)})"
                )

        row = cursor.execute(
            "SELECT version FROM schema_version WHERE id = 1"
        ).fetchone()
        existing_version = int(row[0]) if row else 0
        version = max(existing_version, CURRENT_SCHEMA_VERSION)
        cursor.execute(
            "INSERT OR REPLACE INTO schema_version (id, version, applied_at)"
            " VALUES (1, ?, CURRENT_TIMESTAMP)",
            (version,),
        )
        user_version = cursor.execute("PRAGMA user_version").fetchone()[0]
        if int(user_version) < version:
            cursor.execute(f"PRAGMA user_version = {version}")

    def get_schema_version(self):
        """Current schema version (0 if the table/row is absent)."""
        try:
            row = self.fetch_one(
                "SELECT version FROM schema_version WHERE id = 1"
            )
            return int(row["version"]) if row else 0
        except Exception:
            return 0

    def _insert_default_data(self, cursor):
        """ডিফল্ট ডাটা ইনসার্ট করুন (Environment-based)"""
        import os
        from utils import hash_password

        # Default Admin Role
        cursor.execute("""
            INSERT OR IGNORE INTO roles (id, name, description, permissions)
            VALUES (1, 'Admin', 'Full System Access', 'all')
        """)

        # First-run admin: only created when the owner supplies ADMIN_PASSWORD
        # in the environment. There is no known/default password fallback.
        admin_username = os.getenv('ADMIN_USERNAME', 'admin')
        cursor.execute("SELECT id FROM users WHERE username = ?", (admin_username,))
        if not cursor.fetchone():
            admin_password = os.getenv('ADMIN_PASSWORD', '')
            if len(admin_password) >= 10:
                admin_email = os.getenv('ADMIN_EMAIL', '')
                hashed_password = hash_password(admin_password)
                cursor.execute("""
                    INSERT INTO users (username, password, email, full_name, role_id, is_active)
                    VALUES (?, ?, ?, 'Administrator', 1, 1)
                """, (admin_username, hashed_password, admin_email))
                logger.info("Default admin user created from ADMIN_PASSWORD environment variable")
            else:
                logger.warning(
                    "No admin user exists and ADMIN_PASSWORD (min 10 chars) is not set; "
                    "set it in the environment for first-run admin creation."
                )
        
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
