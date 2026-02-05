"""Quotation Database Operations"""
from db import get_db
def get_quotation_by_number(quotation_no):
    return get_db().fetch_one("SELECT * FROM quotations WHERE quotation_no = ?", (quotation_no,))
