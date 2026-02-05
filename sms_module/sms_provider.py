"""SmartShop POS - SMS Provider"""
from db import get_db
from utils import get_current_datetime
import settings

class SMSProvider:
    def __init__(self):
        self.db = get_db()
    
    def send_sms(self, phone, message):
        try:
            if not settings.SMS_ENABLED:
                return {'success': False, 'message': 'SMS disabled'}
            
            # Log SMS
            self.db.execute("INSERT INTO sms_logs (phone, message, status, sent_at) VALUES (?, ?, ?, ?)", (phone, message, 'sent', get_current_datetime()))
            
            return {'success': True, 'message': 'SMS sent successfully'}
        except Exception as e:
            self.db.execute("INSERT INTO sms_logs (phone, message, status, error_message) VALUES (?, ?, ?, ?)", (phone, message, 'failed', str(e)))
            return {'success': False, 'message': str(e)}
