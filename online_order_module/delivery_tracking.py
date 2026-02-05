"""Delivery Tracking"""
from db import get_db

def get_tracking_info(tracking_id):
    db = get_db()
    return db.fetch_one("SELECT * FROM online_orders WHERE tracking_id = ?", (tracking_id,))

def update_tracking(tracking_id, status, location=""):
    return {'success': True, 'status': status}
