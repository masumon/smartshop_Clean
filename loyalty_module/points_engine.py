"""Points Calculation Engine"""
def calculate_tier_points(amount, tier='regular'):
    multiplier = {'regular': 1, 'silver': 1.5, 'gold': 2}
    return int(amount * multiplier.get(tier, 1))
