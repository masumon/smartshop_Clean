"""Delivery Tracking (update connection pending)."""
from db import get_db

def get_tracking_info(tracking_id):
    db = get_db()
    return db.fetch_one("SELECT * FROM online_orders WHERE tracking_id = ?", (tracking_id,))

def update_tracking(tracking_id, status, location=""):
    return {
        'success': False,
        'status': 'connection_pending',
        'message': 'সংযোগ বাকি / Connection pending: delivery tracking update is not connected yet',
    }
