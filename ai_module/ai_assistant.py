"""SmartShop POS - AI Assistant"""
import settings

class AIAssistant:
    def __init__(self):
        self.enabled = settings.AI_ENABLED
    
    def get_recommendation(self, query):
        if not self.enabled:
            return {'success': False, 'message': 'AI disabled'}
        
        return {'success': True, 'recommendation': 'Sample recommendation'}
    
    def analyze_sales(self, data):
        return {'success': True, 'insights': 'Sales analysis'}


_ai_assistant = None

def get_ai_assistant():
    """AI সহায়ক পান"""
    global _ai_assistant
    if _ai_assistant is None:
        _ai_assistant = AIAssistant()
    return _ai_assistant
