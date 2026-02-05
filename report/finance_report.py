"""Finance Reports"""
from db import get_db
from datetime import datetime

class FinanceReport:
    def __init__(self):
        self.db = get_db()
    
    def get_profit_loss_report(self, start_date, end_date):
        """Get profit/loss report for date range"""
        sales = self.db.fetch_one(
            "SELECT SUM(total_amount) as total, SUM(paid_amount) as paid FROM sales WHERE created_at BETWEEN ? AND ?", 
            (start_date, end_date)
        )
        expenses = self.db.fetch_one(
            "SELECT SUM(amount) as total FROM expenses WHERE expense_date BETWEEN ? AND ?", 
            (start_date, end_date)
        )
        
        total_sales = sales['total'] if sales and sales['total'] else 0
        total_paid = sales['paid'] if sales and sales['paid'] else 0
        total_expenses = expenses['total'] if expenses and expenses['total'] else 0
        
        profit = total_sales - total_expenses
        
        return {
            'total_sales': total_sales,
            'total_paid': total_paid,
            'total_expenses': total_expenses,
            'profit': profit,
            'profit_margin': (profit / total_sales * 100) if total_sales > 0 else 0
        }
    
    def get_today_profit_loss(self):
        """Get today's profit/loss"""
        today = datetime.now().strftime('%Y-%m-%d')
        tomorrow = (datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).replace(day=datetime.now().day + 1 if datetime.now().day < 28 else 1)).strftime('%Y-%m-%d')
        return self.get_profit_loss_report(today, today)
    
    def get_monthly_expense_breakdown(self, year, month):
        """Get expense breakdown by category"""
        query = """
            SELECT ec.category_name, SUM(e.amount) as total
            FROM expenses e
            LEFT JOIN expense_categories ec ON e.category_id = ec.id
            WHERE strftime('%Y', e.expense_date) = ?
            AND strftime('%m', e.expense_date) = ?
            GROUP BY e.category_id, ec.category_name
            ORDER BY total DESC
        """
        return self.db.fetch_all(query, (str(year), f'{month:02d}'))
    
    def get_payment_method_breakdown(self, start_date, end_date):
        """Get payment method breakdown"""
        query = """
            SELECT payment_method, COUNT(*) as transactions, SUM(paid_amount) as total
            FROM sales
            WHERE created_at BETWEEN ? AND ?
            GROUP BY payment_method
            ORDER BY total DESC
        """
        return self.db.fetch_all(query, (start_date, end_date))
    
    def get_revenue_summary(self, start_date, end_date):
        """Get revenue summary"""
        query = """
            SELECT 
                SUM(total_amount) as total_revenue,
                SUM(discount) as total_discount,
                SUM(tax) as total_tax,
                COUNT(*) as transaction_count
            FROM sales
            WHERE created_at BETWEEN ? AND ?
        """
        result = self.db.fetch_one(query, (start_date, end_date))
        return result if result else {
            'total_revenue': 0,
            'total_discount': 0,
            'total_tax': 0,
            'transaction_count': 0
        }

def get_profit_loss_report(start_date, end_date):
    """Generate profit/loss report"""
    report = FinanceReport()
    return report.get_profit_loss_report(start_date, end_date)
