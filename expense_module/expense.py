"""SmartShop POS - Expense Management"""
from db import get_db
from datetime import datetime

class ExpenseManager:
    def __init__(self):
        self.db = get_db()
    
    def get_all_expenses(self):
        query = "SELECT * FROM expenses ORDER BY expense_date DESC"
        return self.db.fetch_all(query)
    
    def create_expense(self, category, amount, description='', expense_date=None):
        if not expense_date:
            expense_date = datetime.now().strftime('%Y-%m-%d')
        
        # Get category ID
        cat_result = self.db.fetch_one("SELECT id FROM expense_categories WHERE name = ?", (category,))
        category_id = cat_result['id'] if cat_result else None
        
        # Generate expense_no
        expense_no = f"EXP-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        query = """
            INSERT INTO expenses (expense_no, category_id, description, amount, expense_date, user_id)
            VALUES (?, ?, ?, ?, ?, 1)
        """
        expense_id = self.db.execute(query, (expense_no, category_id, description, amount, expense_date))
        return {'success': True, 'expense_id': expense_id}
    
    def get_monthly_expenses(self, year, month):
        query = """
            SELECT SUM(amount) as total
            FROM expenses
            WHERE strftime('%Y', expense_date) = ?
            AND strftime('%m', expense_date) = ?
        """
        result = self.db.fetch_one(query, (str(year), f'{month:02d}'))
        return result['total'] if result and result['total'] else 0

_expense_manager = None

def get_expense_manager():
    global _expense_manager
    if _expense_manager is None:
        _expense_manager = ExpenseManager()
    return _expense_manager
