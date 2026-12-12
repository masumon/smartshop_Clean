"""Quotation Database Operations"""
from db import get_db

def get_quotation_by_number(quotation_no):
    return get_db().fetch_one("SELECT * FROM quotations WHERE quotation_no = ?", (quotation_no,))

def get_quotation_by_id(quotation_id):
    return get_db().fetch_one("SELECT * FROM quotations WHERE id = ?", (quotation_id,))

def get_quotation_items(quotation_id):
    return get_db().fetch_all(
        "SELECT qi.*, p.name AS product_name FROM quotation_items qi"
        " LEFT JOIN products p ON qi.product_id = p.id"
        " WHERE qi.quotation_id = ? ORDER BY qi.id", (quotation_id,))
