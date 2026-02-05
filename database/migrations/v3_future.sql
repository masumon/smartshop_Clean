-- SmartShop POS v3.0 Future Enhancements
-- Reserved for future schema changes

-- Settings Table for storing all app configurations
CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT UNIQUE NOT NULL,
    value TEXT,
    category TEXT DEFAULT 'general',
    description TEXT,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create index on key for faster lookups
CREATE INDEX IF NOT EXISTS idx_settings_key ON settings(key);
CREATE INDEX IF NOT EXISTS idx_settings_category ON settings(category);

-- Insert default settings
INSERT OR IGNORE INTO settings (key, value, category, description) VALUES
('shop_name', 'SmartShop', 'shop', 'দোকানের নাম'),
('shop_address', 'Sylhet, Bangladesh', 'shop', 'দোকানের ঠিকানা'),
('shop_phone', '+880-1XXX-XXXXXX', 'shop', 'দোকানের ফোন'),
('shop_email', 'info@smartshop.com', 'shop', 'দোকানের ইমেইল'),
('currency_symbol', '৳', 'financial', 'মুদ্রা চিহ্ন'),
('currency', 'BDT', 'financial', 'মুদ্রা কোড'),
('tax_rate', '0.0', 'financial', 'ট্যাক্স রেট'),
('enable_tax', 'False', 'financial', 'ট্যাক্স সক্রিয়'),
('sms_enabled', 'True', 'sms', 'SMS সেবা সক্রিয়'),
('email_enabled', 'False', 'email', 'ইমেইল সেবা সক্রিয়'),
('loyalty_enabled', 'True', 'loyalty', 'লয়ালটি প্রোগ্রাম সক্রিয়'),
('backup_enabled', 'True', 'backup', 'অটো ব্যাকআপ সক্রিয়'),
('theme_color', '#2563eb', 'ui', 'থিম কালার');

-- Multi-branch support
-- CREATE TABLE branches (...)

-- Advanced inventory tracking
-- CREATE TABLE inventory_movements (...)
