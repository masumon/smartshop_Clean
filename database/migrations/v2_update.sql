-- SmartShop POS v2.0 Updates
-- Add additional columns and indexes

ALTER TABLE products ADD COLUMN barcode_type TEXT DEFAULT 'EAN13';
ALTER TABLE customers ADD COLUMN referral_code TEXT;

CREATE INDEX idx_sales_date ON sales(created_at);
CREATE INDEX idx_products_barcode ON products(barcode);
CREATE INDEX idx_customers_phone ON customers(phone);
