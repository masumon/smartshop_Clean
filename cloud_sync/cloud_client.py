"""Cloud Sync Client"""
import settings

class CloudClient:
    def __init__(self):
        self.enabled = settings.CLOUD_SYNC_ENABLED
    
    def upload(self, file_path):
        if not self.enabled:
            return {'success': False, 'message': 'Cloud sync disabled'}
        return {'success': True}
    
    def download(self, file_path):
        return {'success': True}
