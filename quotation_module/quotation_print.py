"""Quotation Print Module (connection pending).

The quotation-print feature is kept, but no printer/PDF printing is
connected yet, so this must never report a fake successful print.
"""


def print_quotation(quotation_id):
    """Report honestly that quotation printing is not connected yet."""
    return {
        'success': False,
        'status': 'connection_pending',
        'quotation_id': quotation_id,
        'message': (
            'সংযোগ বাকি / Connection pending: quotation printing '
            'is not connected yet'
        ),
    }
