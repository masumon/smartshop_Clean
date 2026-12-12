"""Quotation UI Components (connection pending).

The quotation-form feature is kept, but its UI is not implemented yet,
so this must never silently pretend the form was shown.
"""


def show_quotation_form():
    """Report honestly that the quotation form is not available yet."""
    return {
        'success': False,
        'status': 'connection_pending',
        'message': (
            'সংযোগ বাকি / Connection pending: quotation form '
            'is not implemented yet'
        ),
    }
