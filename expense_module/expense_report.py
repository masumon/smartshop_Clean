"""Expense Reports"""
from db import get_db

def generate_expense_report(start_date, end_date):
    db = get_db()
    return db.fetch_all("SELECT * FROM expenses WHERE expense_date BETWEEN ? AND ? ORDER BY expense_date", (start_date, end_date))
