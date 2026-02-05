"""Expense Categories"""
from db import get_db

def get_all_categories():
    return get_db().fetch_all("SELECT * FROM expense_categories ORDER BY name")
