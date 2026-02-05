"""Warranty Claims"""
from db import get_db
from utils import get_current_datetime

def create_claim(warranty_id, description):
    db = get_db()
    db.execute("INSERT INTO warranty_claims (warranty_id, claim_description, claimed_at) VALUES (?, ?, ?)", (warranty_id, description, get_current_datetime()))
    return {'success': True}

def resolve_claim(claim_id, resolution):
    db = get_db()
    db.execute("UPDATE warranty_claims SET claim_status = 'resolved', resolution = ?, resolved_at = ? WHERE id = ?", (resolution, get_current_datetime(), claim_id))
    return {'success': True}
