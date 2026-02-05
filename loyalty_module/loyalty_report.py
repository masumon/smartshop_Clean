"""Loyalty Reports"""
from db import get_db

def get_top_customers():
    return get_db().fetch_all("SELECT * FROM customers WHERE loyalty_points > 0 ORDER BY loyalty_points DESC LIMIT 50")
