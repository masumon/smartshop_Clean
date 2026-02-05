"""Convert Quotation to Sale"""
from db import get_db
from sale.sale import get_sale_manager

def convert_to_sale(quotation_id):
    db = get_db()
    quotation = db.fetch_one("SELECT * FROM quotations WHERE id = ?", (quotation_id,))
    if not quotation:
        return {'success': False}
    
    items = db.fetch_all("SELECT * FROM quotation_items WHERE quotation_id = ?", (quotation_id,))
    sale_items = [dict(item) for item in items]
    
    sale_manager = get_sale_manager()
    result = sale_manager.create_sale(quotation['customer_id'], quotation['user_id'], sale_items, quotation['discount'], quotation['tax'])
    
    if result['success']:
        db.execute("UPDATE quotations SET converted_to_sale = 1, status = 'converted' WHERE id = ?", (quotation_id,))
    
    return result
