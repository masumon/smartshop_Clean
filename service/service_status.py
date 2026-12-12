"""Service Status Tracker (Step 5)

Canonical repair flow (stored in ``services.status``):

    received -> in_progress -> done -> delivered

``waiting_parts`` is a side state off ``in_progress`` (the job waits for
a part, then resumes). ``cancelled`` is terminal from any open state.
Legacy names are accepted on input and mapped: ``pending`` ->
``received``, ``completed`` -> ``done``. Anything else is rejected.
"""

SERVICE_STATUS = ['received', 'in_progress', 'waiting_parts', 'done',
                  'delivered', 'cancelled']

# Backwards-compatible names used by the old UI / old code.
LEGACY_STATUS_MAP = {
    'pending': 'received',
    'completed': 'done',
}

STATUS_DESCRIPTIONS = {
    'received': 'গৃহীত (নতুন সার্ভিস রিকোয়েস্ট)',
    'in_progress': 'চলমান (টেকনিশিয়ান কাজ করছে)',
    'waiting_parts': 'অংশের অপেক্ষা (যন্ত্রাংশ অর্ডার করা হয়েছে)',
    'done': 'সম্পন্ন (সেবা শেষ, ডেলিভারির অপেক্ষায়)',
    'delivered': 'ডেলিভারি সম্পন্ন (গ্রাহক পণ্য নিয়েছেন)',
    'cancelled': 'বাতিল করা হয়েছে',
}

STATUS_COLORS = {
    'received': '#FF6B6B',
    'in_progress': '#4ECDC4',
    'waiting_parts': '#FFE66D',
    'done': '#95E1D3',
    'delivered': '#2ECC71',
    'cancelled': '#C7CEEA',
}

# Allowed next states from each state (empty = terminal).
ALLOWED_TRANSITIONS = {
    'received': ('in_progress', 'cancelled'),
    'in_progress': ('waiting_parts', 'done', 'cancelled'),
    'waiting_parts': ('in_progress', 'done', 'cancelled'),
    'done': ('delivered',),
    'delivered': (),
    'cancelled': (),
}


def normalize_status(status):
    """Map a legacy/unknown status to its canonical name (or None)."""
    if not isinstance(status, str):
        return None
    text = status.strip().lower()
    text = LEGACY_STATUS_MAP.get(text, text)
    return text if text in SERVICE_STATUS else None


def can_transition(current, target):
    """True when ``current -> target`` follows the repair flow."""
    current = normalize_status(current)
    target = normalize_status(target)
    if current is None or target is None:
        return False
    return target in ALLOWED_TRANSITIONS.get(current, ())
