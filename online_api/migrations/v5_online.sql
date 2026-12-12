-- SmartShop POS v5 — POS's OWN separate online database (Step 7).
--
-- This is a SEPARATE database from both (1) the local offline POS database
-- (database/smartshop.db) and (2) ABO Enterprise's database. The POS never
-- touches ABO's database directly; the online DB is the POS's own store for
-- synced data and owner/admin access. Nothing here reads or writes ABO.
--
-- PORTABILITY: this file is written so the same statements run on
-- PostgreSQL (the real online DB) AND on SQLite (local tests via
-- online_api/online_db.py). Rules followed:
--   * CREATE TABLE / CREATE INDEX ... IF NOT EXISTS everywhere (idempotent).
--   * Plain types only: INTEGER, TEXT, NUMERIC(12,2), TIMESTAMP.
--     NUMERIC(12,2) is exact money in both engines; see core/money.py —
--     money is computed as Decimal and quantized to 2dp (BDT) at the
--     boundary before it is stored. Never use REAL/float for money here.
--   * No SERIAL / GENERATED ... AS IDENTITY: ids are INTEGER PRIMARY KEY.
--     On PostgreSQL the deployment step swaps these to
--     "BIGINT GENERATED ALWAYS AS IDENTITY" (or SERIAL); the sync layer
--     assigns ids explicitly when mirroring local rows, so the portable
--     form is valid DDL on both engines as written.
--   * Timestamps use CURRENT_TIMESTAMP in both engines.
--   * NUMERIC(12,2) is exact money on PostgreSQL. On SQLite a NUMERIC
--     column stores a fractional value as REAL (binary float), so a raw
--     SQL SUM can return 0.30000000000000004; that is why every read of
--     money in online_db.py goes through core.money (Decimal, quantized
--     to 2dp) at the boundary. Never trust a raw SQLite float sum.
--   * updated_at triggers below are the SQLite form. The PostgreSQL
--     equivalent is the commented block at the end of this file.
--
-- SYNC / DEDUP: sales, payments and stock_movements each carry a
-- idempotency_key (TEXT UNIQUE). The sync layer generates one stable key
-- per local event (e.g. "sale:<local_id>" / "pay:<local_id>"); re-sending
-- the same event hits the UNIQUE constraint instead of double-booking.
-- local_id on each mirrored table is the id of the same row in the local
-- offline POS database, so a local row maps to exactly one online row.
--
-- dashboard_summary is PRECOMPUTED (one row per date), rebuilt by
-- online_api.online_db.recompute_dashboard_summary() from the real rows.
-- It is never hand-edited; the API/dashboard reads it instead of scanning
-- the sales tables on every page view.

-- ---------------------------------------------------------------------------
-- api_users: accounts allowed to call the online API / owner admin.
-- Passwords are bcrypt hashes only (see online_db.seed_api_user);
-- plaintext passwords are never stored here.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS api_users (
    id            INTEGER PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('owner', 'admin', 'manager', 'viewer')),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    last_login_at TIMESTAMP,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_api_users_role ON api_users(role);
CREATE INDEX IF NOT EXISTS idx_api_users_updated_at ON api_users(updated_at);

-- ---------------------------------------------------------------------------
-- products: mirror of the local POS products table (local core: db.py).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS products (
    id              INTEGER PRIMARY KEY,
    local_id        INTEGER UNIQUE,
    barcode         TEXT UNIQUE,
    name            TEXT NOT NULL,
    category        TEXT,
    brand           TEXT,
    unit            TEXT NOT NULL DEFAULT 'pcs',
    purchase_price  NUMERIC(12,2) NOT NULL DEFAULT 0,
    sale_price      NUMERIC(12,2) NOT NULL,
    stock_quantity  INTEGER NOT NULL DEFAULT 0,
    low_stock_alert INTEGER NOT NULL DEFAULT 10,
    description     TEXT,
    warranty_days   INTEGER NOT NULL DEFAULT 0,
    barcode_type    TEXT NOT NULL DEFAULT 'EAN13',
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_products_barcode ON products(barcode);
CREATE INDEX IF NOT EXISTS idx_products_name ON products(name);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
CREATE INDEX IF NOT EXISTS idx_products_updated_at ON products(updated_at);
CREATE INDEX IF NOT EXISTS idx_products_low_stock ON products(stock_quantity, low_stock_alert);

-- ---------------------------------------------------------------------------
-- customers: mirror of the local POS customers table.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS customers (
    id                INTEGER PRIMARY KEY,
    local_id          INTEGER UNIQUE,
    name              TEXT NOT NULL,
    phone             TEXT UNIQUE NOT NULL,
    email             TEXT,
    address           TEXT,
    customer_group_id INTEGER,
    referral_code     TEXT,
    loyalty_points    INTEGER NOT NULL DEFAULT 0,
    total_purchase    NUMERIC(12,2) NOT NULL DEFAULT 0,
    is_active         INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone);
CREATE INDEX IF NOT EXISTS idx_customers_updated_at ON customers(updated_at);

-- ---------------------------------------------------------------------------
-- sales: one row per sale. due_amount is the still-outstanding due.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sales (
    id              INTEGER PRIMARY KEY,
    local_id        INTEGER UNIQUE,
    invoice_no      TEXT UNIQUE NOT NULL,
    customer_id     INTEGER,
    total_amount    NUMERIC(12,2) NOT NULL,
    discount        NUMERIC(12,2) NOT NULL DEFAULT 0,
    tax             NUMERIC(12,2) NOT NULL DEFAULT 0,
    paid_amount     NUMERIC(12,2) NOT NULL DEFAULT 0,
    due_amount      NUMERIC(12,2) NOT NULL DEFAULT 0,
    payment_method  TEXT,
    status          TEXT NOT NULL DEFAULT 'completed'
                    CHECK (status IN ('completed', 'refunded', 'cancelled', 'pending')),
    notes           TEXT,
    idempotency_key TEXT UNIQUE,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (customer_id) REFERENCES customers(id)
);
CREATE INDEX IF NOT EXISTS idx_sales_customer_id ON sales(customer_id);
CREATE INDEX IF NOT EXISTS idx_sales_invoice_no ON sales(invoice_no);
CREATE INDEX IF NOT EXISTS idx_sales_created_at ON sales(created_at);
CREATE INDEX IF NOT EXISTS idx_sales_updated_at ON sales(updated_at);
CREATE INDEX IF NOT EXISTS idx_sales_idempotency_key ON sales(idempotency_key);
CREATE INDEX IF NOT EXISTS idx_sales_status ON sales(status);

-- ---------------------------------------------------------------------------
-- sale_items: lines of a sale. unit_price/total_price are the prices
-- actually charged; profit is derived from products.purchase_price.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sale_items (
    id          INTEGER PRIMARY KEY,
    local_id    INTEGER UNIQUE,
    sale_id     INTEGER NOT NULL,
    product_id  INTEGER NOT NULL,
    quantity    INTEGER NOT NULL,
    unit_price  NUMERIC(12,2) NOT NULL,
    total_price NUMERIC(12,2) NOT NULL,
    discount    NUMERIC(12,2) NOT NULL DEFAULT 0,
    created_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id)
);
CREATE INDEX IF NOT EXISTS idx_sale_items_sale_id ON sale_items(sale_id);
CREATE INDEX IF NOT EXISTS idx_sale_items_product_id ON sale_items(product_id);
CREATE INDEX IF NOT EXISTS idx_sale_items_updated_at ON sale_items(updated_at);

-- ---------------------------------------------------------------------------
-- stock_movements: every stock change (sale, purchase, return, adjust...).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS stock_movements (
    id              INTEGER PRIMARY KEY,
    local_id        INTEGER UNIQUE,
    product_id      INTEGER NOT NULL,
    movement_type   TEXT NOT NULL,
    quantity        INTEGER NOT NULL,
    stock_before    INTEGER NOT NULL,
    stock_after     INTEGER NOT NULL,
    unit_cost       NUMERIC(12,2),
    supplier        TEXT,
    reason          TEXT,
    reference       TEXT,
    idempotency_key TEXT UNIQUE,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (product_id) REFERENCES products(id)
);
CREATE INDEX IF NOT EXISTS idx_stock_movements_product_id ON stock_movements(product_id);
CREATE INDEX IF NOT EXISTS idx_stock_movements_created_at ON stock_movements(created_at);
CREATE INDEX IF NOT EXISTS idx_stock_movements_updated_at ON stock_movements(updated_at);
CREATE INDEX IF NOT EXISTS idx_stock_movements_idempotency_key ON stock_movements(idempotency_key);

-- ---------------------------------------------------------------------------
-- payments: money received per sale (cash, bKash, Nagad, card, ...).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS payments (
    id              INTEGER PRIMARY KEY,
    local_id        INTEGER UNIQUE,
    sale_id         INTEGER,
    payment_method  TEXT,
    amount          NUMERIC(12,2) NOT NULL,
    transaction_id  TEXT,
    status          TEXT NOT NULL DEFAULT 'completed'
                    CHECK (status IN ('completed', 'pending', 'failed', 'refunded')),
    idempotency_key TEXT UNIQUE,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (sale_id) REFERENCES sales(id)
);
CREATE INDEX IF NOT EXISTS idx_payments_sale_id ON payments(sale_id);
CREATE INDEX IF NOT EXISTS idx_payments_created_at ON payments(created_at);
CREATE INDEX IF NOT EXISTS idx_payments_updated_at ON payments(updated_at);
CREATE INDEX IF NOT EXISTS idx_payments_idempotency_key ON payments(idempotency_key);
CREATE INDEX IF NOT EXISTS idx_payments_transaction_id ON payments(transaction_id);

-- ---------------------------------------------------------------------------
-- sync_state: one row per synced entity — where the local <-> online sync
-- stands. The sync engine (Step 8) reads/writes this; the API never
-- invents sync progress from anywhere else.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sync_state (
    entity_type   TEXT NOT NULL,
    entity_id     INTEGER NOT NULL,
    online_id     INTEGER,
    last_synced_at TIMESTAMP,
    status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending', 'synced', 'failed')),
    error         TEXT,
    attempts      INTEGER NOT NULL DEFAULT 0,
    created_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (entity_type, entity_id)
);
CREATE INDEX IF NOT EXISTS idx_sync_state_status ON sync_state(status);
CREATE INDEX IF NOT EXISTS idx_sync_state_updated_at ON sync_state(updated_at);

-- ---------------------------------------------------------------------------
-- dashboard_summary: PRECOMPUTED one row per date (rebuilt from real rows
-- by online_db.recompute_dashboard_summary; never hand-edited).
--   total_sales    = SUM(total_amount) of completed sales that day.
--   total_orders   = COUNT of completed sales that day.
--   total_profit   = SUM over that day's sale_items of
--                    (unit_price - products.purchase_price) * quantity
--                    - item discount (uses the product's current
--                    purchase_price; see recompute_dashboard_summary).
--   low_stock_count = products with stock_quantity <= low_stock_alert
--                    (active products; snapshot at recompute time).
--   due_total      = SUM(due_amount) still outstanding across ALL
--                    completed sales (cumulative, not just that day;
--                    cancelled/refunded sales are never owed).
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS dashboard_summary (
    date            TEXT PRIMARY KEY,
    total_sales     NUMERIC(12,2) NOT NULL DEFAULT 0,
    total_orders    INTEGER NOT NULL DEFAULT 0,
    total_profit    NUMERIC(12,2) NOT NULL DEFAULT 0,
    low_stock_count INTEGER NOT NULL DEFAULT 0,
    due_total       NUMERIC(12,2) NOT NULL DEFAULT 0,
    computed_at     TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ---------------------------------------------------------------------------
-- updated_at triggers (SQLite form). Each UPDATE stamps updated_at to now.
-- Idempotent: CREATE TRIGGER IF NOT EXISTS.
-- The WHEN guard (fire only when the statement itself did not change
-- updated_at) preserves an updated_at the application set explicitly.
-- These triggers also rely on SQLite's default recursive_triggers=OFF:
-- the trigger's own UPDATE must not re-fire the trigger. Never enable
-- recursive_triggers on an online-DB connection (online_db.get_conn
-- does not). The PostgreSQL form below is a BEFORE trigger and has no
-- such requirement.
-- ---------------------------------------------------------------------------
CREATE TRIGGER IF NOT EXISTS trg_api_users_updated_at
AFTER UPDATE ON api_users
FOR EACH ROW
WHEN OLD.updated_at = NEW.updated_at
BEGIN
    UPDATE api_users SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_products_updated_at
AFTER UPDATE ON products
FOR EACH ROW
WHEN OLD.updated_at = NEW.updated_at
BEGIN
    UPDATE products SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_customers_updated_at
AFTER UPDATE ON customers
FOR EACH ROW
WHEN OLD.updated_at = NEW.updated_at
BEGIN
    UPDATE customers SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_sales_updated_at
AFTER UPDATE ON sales
FOR EACH ROW
WHEN OLD.updated_at = NEW.updated_at
BEGIN
    UPDATE sales SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_sale_items_updated_at
AFTER UPDATE ON sale_items
FOR EACH ROW
WHEN OLD.updated_at = NEW.updated_at
BEGIN
    UPDATE sale_items SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_stock_movements_updated_at
AFTER UPDATE ON stock_movements
FOR EACH ROW
WHEN OLD.updated_at = NEW.updated_at
BEGIN
    UPDATE stock_movements SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_payments_updated_at
AFTER UPDATE ON payments
FOR EACH ROW
WHEN OLD.updated_at = NEW.updated_at
BEGIN
    UPDATE payments SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

CREATE TRIGGER IF NOT EXISTS trg_sync_state_updated_at
AFTER UPDATE ON sync_state
FOR EACH ROW
WHEN OLD.updated_at = NEW.updated_at
BEGIN
    UPDATE sync_state SET updated_at = CURRENT_TIMESTAMP
    WHERE entity_type = NEW.entity_type AND entity_id = NEW.entity_id;
END;

-- ---------------------------------------------------------------------------
-- PostgreSQL equivalent of the updated_at triggers (for the real online
-- deployment; NOT executed by the SQLite loader — kept here as the
-- reference so the deployment step copies it verbatim):
--
-- CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger AS $$
-- BEGIN
--     NEW.updated_at = CURRENT_TIMESTAMP;
--     RETURN NEW;
-- END;
-- $$ LANGUAGE plpgsql;
--
-- CREATE TRIGGER trg_api_users_updated_at
--     BEFORE UPDATE ON api_users
--     FOR EACH ROW EXECUTE FUNCTION set_updated_at();
-- -- (repeat the CREATE TRIGGER line for products, customers, sales,
-- --  sale_items, stock_movements, payments, sync_state)
-- ---------------------------------------------------------------------------
