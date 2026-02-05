"""Notification Center"""
class NotificationCenter:
    def __init__(self):
        self.notifications = []
    
    def add_notification(self, title, message, level='info'):
        self.notifications.append({'title': title, 'message': message, 'level': level})
    
    def get_notifications(self):
        return self.notifications
    
    def clear_notifications(self):
        self.notifications = []
