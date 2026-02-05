"""Mobile API Connector"""
import requests

class MobileAPIConnector:
    def __init__(self, base_url):
        self.base_url = base_url
    
    def make_request(self, endpoint, method='GET', data=None):
        url = f"{self.base_url}/{endpoint}"
        if method == 'GET':
            response = requests.get(url)
        elif method == 'POST':
            response = requests.post(url, json=data)
        return response.json()
