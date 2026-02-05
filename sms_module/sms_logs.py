"""SMS Logs"""
from db import get_db

def get_sms_logs(limit=100):
    return get_db().fetch_all("SELECT * FROM sms_logs ORDER BY created_at DESC LIMIT ?", (limit,))
