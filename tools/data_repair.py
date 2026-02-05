"""Data Repair Tool"""
from db import get_db

def repair_corrupted_data():
    """Repair corrupted or inconsistent data"""
    db = get_db()
    
    # Fix negative stock
    db.execute("UPDATE products SET stock_quantity = 0 WHERE stock_quantity < 0")
    
    # Fix null customer names
    db.execute("UPDATE customers SET name = 'Unknown Customer' WHERE name IS NULL OR name = ''")
    
    # Recalculate customer total purchase
    db.execute("""
        UPDATE customers SET total_purchase = (
            SELECT COALESCE(SUM(total_amount), 0)
            FROM sales
            WHERE sales.customer_id = customers.id
        )
    """)
    
    return {'success': True, 'message': 'Data repair completed'}

def validate_database():
    """Validate database integrity"""
    db = get_db()
    
    issues = []
    
    # Check for products with no price
    products_no_price = db.fetch_all("SELECT id, name FROM products WHERE sale_price = 0 OR sale_price IS NULL")
    if products_no_price:
        issues.append(f"Found {len(products_no_price)} products with no price")
    
    # Check for orphaned sale items
    orphaned_items = db.fetch_all("""
        SELECT si.id FROM sale_items si
        LEFT JOIN sales s ON si.sale_id = s.id
        WHERE s.id IS NULL
    """)
    if orphaned_items:
        issues.append(f"Found {len(orphaned_items)} orphaned sale items")
    
    return {
        'success': len(issues) == 0,
        'issues': issues
    }

if __name__ == '__main__':
    print("Running data repair...")
    result = repair_corrupted_data()
    print(result['message'])
    
    print("\nValidating database...")
    validation = validate_database()
    if validation['success']:
        print("Database is valid")
    else:
        print("Issues found:")
        for issue in validation['issues']:
            print(f"  - {issue}")
