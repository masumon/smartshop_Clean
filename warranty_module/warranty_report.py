"""Warranty Reports"""
from db import get_db

def get_warranty_report():
    db = get_db()
    return db.fetch_all("SELECT * FROM warranties ORDER BY created_at DESC LIMIT 100")
