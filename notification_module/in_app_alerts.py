"""In-App Alerts (local, real)."""
from notification_module.notification_center import LEVELS


def show_alert(message, alert_type='info'):
    return {'message': message,
            'type': alert_type if alert_type in LEVELS else 'info'}
