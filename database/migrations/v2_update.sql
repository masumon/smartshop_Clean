-- SmartShop POS v2.0 Updates
-- Add additional columns and indexes.
-- Idempotency: db.py init_database() adds these columns only when missing and
-- run_migrations.py tolerates "duplicate column" on re-runs; indexes below
-- use IF NOT EXISTS. Safe to apply repeatedly.

ALTER TABLE products ADD COLUMN barcode_type TEXT DEFAULT 'EAN13';
ALTER TABLE customers ADD COLUMN referral_code TEXT;

CREATE INDEX IF NOT EXISTS idx_sales_created_at ON sales(created_at);
CREATE INDEX IF NOT EXISTS idx_products_barcode ON products(barcode);
CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone);
