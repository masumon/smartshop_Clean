"""Points Calculation Engine (Step 5)

Earn rule: 1 loyalty point per ``EARN_TAKA_PER_POINT`` (৳100) of sale
total, rounded down -- a ৳250 sale earns 2 points, a ৳99 sale earns 0.
The rule lives here so the sale flow, quotation conversion and any
later promotion all earn identically.
"""
from core.money import to_decimal

# Taka spent per loyalty point earned.
EARN_TAKA_PER_POINT = 100


def earn_points_for_amount(amount):
    """Points earned for a sale total (int, >= 0)."""
    total = to_decimal(amount)
    if total <= 0:
        return 0
    return int(total // EARN_TAKA_PER_POINT)


def calculate_tier_points(amount, tier='regular'):
    multiplier = {'regular': 1, 'silver': 1.5, 'gold': 2}
    return int(amount * multiplier.get(tier, 1))
