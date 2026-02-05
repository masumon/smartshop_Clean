"""
SmartShop POS - Report Core
রিপোর্ট জেনারেশন কোর (SQL Injection Safe)
"""
from db import get_db

class ReportCore:
    def __init__(self):
        self.db = get_db()

    # Whitelist of allowed tables to prevent SQL injection
    ALLOWED_TABLES = {
        'sales', 'customers', 'products', 'stock_movements',
        'payments', 'expenses', 'services', 'warranty_claims',
        'quotations', 'loyalty_transactions', 'online_orders'
    }

    # Whitelist of allowed date fields
    ALLOWED_DATE_FIELDS = {
        'created_at', 'updated_at', 'transaction_date', 'service_date',
        'warranty_date', 'quote_date', 'order_date', 'payment_date'
    }

    def get_date_range_data(self, table, start_date, end_date, date_field='created_at'):
        """
        টেবিল থেকে তারিখ রেঞ্জ ডেটা পান (SQL Injection Safe)

        Args:
            table: টেবিল নাম (whitelist করা)
            start_date: শুরু তারিখ
            end_date: শেষ তারিখ
            date_field: তারিখ ফিল্ড নাম (whitelist করা)

        Returns:
            পরিসীমা ডেটা
        """
        # Validate table name against whitelist
        if table not in self.ALLOWED_TABLES:
            raise ValueError(f"❌ Invalid table: {table}")

        # Validate date field against whitelist
        if date_field not in self.ALLOWED_DATE_FIELDS:
            raise ValueError(f"❌ Invalid date field: {date_field}")

        # Build query safely (table and field names are whitelisted)
        query = f"SELECT * FROM {table} WHERE {date_field} BETWEEN ? AND ? ORDER BY {date_field} DESC"
        return self.db.fetch_all(query, (start_date, end_date))

    def get_summary_data(self, table, group_by=None, date_field='created_at'):
        """
        সারসংক্ষেপ ডেটা পান
        """
        if table not in self.ALLOWED_TABLES:
            raise ValueError(f"❌ Invalid table: {table}")

        if date_field not in self.ALLOWED_DATE_FIELDS:
            raise ValueError(f"❌ Invalid date field: {date_field}")

        if group_by and group_by not in self.ALLOWED_DATE_FIELDS and group_by != 'status':
            raise ValueError(f"❌ Invalid group_by field: {group_by}")

        query = f"SELECT COUNT(*) as total FROM {table}"
        return self.db.fetch_one(query)
