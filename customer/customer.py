"""SmartShop POS - Customer Management"""
from db import get_db
from utils import validate_email

class CustomerManager:
    def __init__(self):
        self.db = get_db()
    
    def get_all_customers(self):
        query = "SELECT * FROM customers WHERE is_active = 1 ORDER BY name"
        return self.db.fetch_all(query)
    
    def add_customer(self, name, phone, email='', address='', customer_group='Regular'):
        # Input validation
        if not name or not isinstance(name, str) or len(name.strip()) < 2:
            return {'success': False, 'message': 'নাম অবশ্যই ২ অক্ষরের বেশি হতে হবে'}

        if not phone or not isinstance(phone, str):
            return {'success': False, 'message': 'ফোন নম্বর প্রয়োজন'}

        if email:
            email_validation = validate_email(email)
            if email_validation is not True:
                return {'success': False, 'message': email_validation}

        # Check if phone already exists
        existing = self.db.fetch_one("SELECT id FROM customers WHERE phone = ?", (phone,))
        if existing:
            return {'success': False, 'message': 'ফোন নম্বর ইতিমধ্যে আছে'}

        query = """
            INSERT INTO customers (name, phone, email, address)
            VALUES (?, ?, ?, ?)
        """
        customer_id = self.db.execute(query, (name, phone, email, address))
        return {'success': True, 'customer_id': customer_id}

    def create_customer(self, **kwargs):
        """Alias for add_customer for compatibility"""
        return self.add_customer(
            kwargs.get('name'),
            kwargs.get('phone'),
            kwargs.get('email', ''),
            kwargs.get('address', ''),
            kwargs.get('customer_group', 'Regular')
        )
    
    def get_customer_by_id(self, customer_id):
        query = "SELECT * FROM customers WHERE id = ?"
        return self.db.fetch_one(query, (customer_id,))

    def get_customer_by_phone(self, phone):
        """Get customer by phone number"""
        query = "SELECT * FROM customers WHERE phone = ? AND is_active = 1"
        return self.db.fetch_one(query, (phone,))

    def search_customers(self, search_term):
        """Search customers by name or phone"""
        query = """
            SELECT * FROM customers
            WHERE (name LIKE ? OR phone LIKE ?) AND is_active = 1
            ORDER BY name
        """
        search = f"%{search_term}%"
        return self.db.fetch_all(query, (search, search))

    def update_customer(self, customer_id, **kwargs):
        """Update customer information (SQL Injection Safe)"""
        # Input validation for email if provided
        if 'email' in kwargs and kwargs['email']:
            email_validation = validate_email(kwargs['email'])
            if email_validation is not True:
                return {'success': False, 'message': email_validation}

        # Input validation for name if provided
        if 'name' in kwargs and kwargs['name']:
            if len(kwargs['name'].strip()) < 2:
                return {'success': False, 'message': 'নাম অবশ্যই ২ অক্ষরের বেশি হতে হবে'}

        # Allowed fields to prevent SQL injection
        allowed_fields = {'name', 'phone', 'email', 'address', 'customer_group', 'credit_limit', 'notes'}
        fields = []
        values = []

        for key, value in kwargs.items():
            # Only allow whitelisted fields
            if key in allowed_fields and value is not None:
                fields.append(f"{key} = ?")
                values.append(value)

        if not fields:
            return {'success': False, 'message': 'No fields to update'}

        # Build parameterized query safely
        values.append(customer_id)
        query = f"UPDATE customers SET {', '.join(fields)} WHERE id = ?"
        self.db.execute(query, tuple(values))
        return {'success': True}

    def delete_customer(self, customer_id):
        """Soft delete customer (set is_active = 0)"""
        self.db.execute("UPDATE customers SET is_active = 0 WHERE id = ?", (customer_id,))
        return {'success': True}

_customer_manager = None

def get_customer_manager():
    global _customer_manager
    if _customer_manager is None:
        _customer_manager = CustomerManager()
    return _customer_manager
