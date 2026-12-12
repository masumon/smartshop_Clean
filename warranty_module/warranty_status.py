"""Warranty Status (Step 5)

``active``: inside its warranty_end date. ``expired``: past warranty_end
(set when a claim is refused or by the expiry check). ``claimed``:
kept for legacy rows (claims now live in warranty_claims with their own
pending/resolved/rejected status). ``void``: cancelled by the shop.
"""
WARRANTY_STATUS = ['active', 'expired', 'claimed', 'void']
