"""SMS নোটিফিকেশন মডিউল"""
import logging

logger = logging.getLogger(__name__)

class SMSNotifier:
    """SMS পাঠানোর ক্লাস"""
    
    def __init__(self):
        self.providers = {
            'twilio': self._twilio_send,
            'nexmo': self._nexmo_send,
            'local': self._local_send
        }
        self.current_provider = 'local'
    
    def send_sms(self, phone, message, provider=None):
        """SMS পাঠান"""
        try:
            provider = provider or self.current_provider
            if provider not in self.providers:
                return {"success": False, "error": f"অজ্ঞাত প্রোভাইডার: {provider}"}
            
            result = self.providers[provider](phone, message)
            logger.info(f"SMS পাঠানো হয়েছে: {phone}")
            return result
        except Exception as e:
            logger.error(f"SMS পাঠানো ব্যর্থ: {str(e)}")
            return {"success": False, "error": str(e)}
    
    def _twilio_send(self, phone, message):
        """Twilio এর মাধ্যমে SMS পাঠান"""
        try:
            # Twilio integration code would go here
            return {"success": True, "message": "SMS পাঠানো হয়েছে (Twilio)"}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def _nexmo_send(self, phone, message):
        """Nexmo এর মাধ্যমে SMS পাঠান"""
        try:
            # Nexmo integration code would go here
            return {"success": True, "message": "SMS পাঠানো হয়েছে (Nexmo)"}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def _local_send(self, phone, message):
        """স্থানীয় পরীক্ষার জন্য SMS লগ করুন"""
        logger.info(f"[LOCAL SMS] To: {phone}, Message: {message}")
        return {"success": True, "message": "SMS লগ করা হয়েছে"}

_sms_notifier = None

def get_sms_notifier():
    """SMS নোটিফায়ার পান"""
    global _sms_notifier
    if _sms_notifier is None:
        _sms_notifier = SMSNotifier()
    return _sms_notifier
