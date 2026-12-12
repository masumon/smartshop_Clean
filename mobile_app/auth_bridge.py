"""Auth Bridge for Mobile (connection pending).

Never authenticate a token that was not verified.
"""
def authenticate_mobile_user(token):
    return {'success': False, 'status': 'connection_pending', 'message': 'সংযোগ বাকি / Connection pending: Mobile authentication is not connected yet'}
