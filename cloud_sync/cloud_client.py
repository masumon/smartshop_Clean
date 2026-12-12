"""Cloud Sync Client (connection pending)."""
import settings

def _pending():
    return {'success': False, 'status': 'connection_pending', 'message': 'সংযোগ বাকি / Connection pending: Cloud sync is not connected yet'}

class CloudClient:
    def __init__(self):
        self.enabled = False
    def upload(self, file_path):
        return _pending()
    def download(self, file_path):
        return _pending()
