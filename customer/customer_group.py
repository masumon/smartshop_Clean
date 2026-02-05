"""SmartShop POS - Customer Groups"""
from db import get_db

class CustomerGroupManager:
    def __init__(self):
        self.db = get_db()
    
    def get_all_groups(self):
        return self.db.fetch_all("SELECT * FROM customer_groups ORDER BY name")
    
    def create_group(self, name, discount_percent=0, description=""):
        self.db.execute("INSERT INTO customer_groups (name, discount_percent, description) VALUES (?, ?, ?)", (name, discount_percent, description))
        return {'success': True}
