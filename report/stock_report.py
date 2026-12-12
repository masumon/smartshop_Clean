"""SmartShop POS - Stock Report (real figures from the local DB).

Fixes vs the old version:
  * ``get_stock_summary`` labelled SUM(stock_quantity) as
    "total_stock_value" — a unit count, not money. It now returns
    ``total_stock_units`` (units) plus ``stock_value_sale`` (units x
    sale price) and ``stock_value_cost`` (units x purchase price);
    ``total_stock_value`` is kept as the sale-price value for existing
    callers (ui_reports.py).
  * Low stock now uses each product's own ``low_stock_alert`` level
    instead of a hardcoded 10.
  * SUM/COUNT NULLs on an empty catalogue are coerced to 0.
"""
from core.money import quantize_bdt, to_decimal
from db import get_db


def _money(value):
    return float(quantize_bdt(to_decimal(value)))


class StockReport:
    def __init__(self, db=None):
        self.db = db or get_db()

    def get_current_stock(self):
        """Get all current stock items"""
        query = "SELECT * FROM products WHERE is_active = 1 ORDER BY name"
        return self.db.fetch_all(query)

    def get_low_stock_items(self, threshold=None):
        """Items at or below their own low-stock alert level.

        ``threshold`` overrides every product's own level when given.
        """
        if threshold is None:
            query = ("SELECT * FROM products WHERE stock_quantity <= "
                     "low_stock_alert AND is_active = 1 "
                     "ORDER BY stock_quantity")
            return self.db.fetch_all(query)
        query = ("SELECT * FROM products WHERE stock_quantity <= ? "
                 "AND is_active = 1 ORDER BY stock_quantity")
        return self.db.fetch_all(query, (threshold,))

    def get_out_of_stock_items(self):
        """Get out of stock items"""
        query = "SELECT * FROM products WHERE stock_quantity = 0 AND is_active = 1 ORDER BY name"
        return self.db.fetch_all(query)

    def get_stock_summary(self):
        """Stock summary statistics (real money values, zeros if empty)."""
        query = """
            SELECT
                COUNT(*) as total_products,
                COALESCE(SUM(stock_quantity), 0) as total_stock_units,
                COALESCE(SUM(stock_quantity * sale_price), 0) as stock_value_sale,
                COALESCE(SUM(stock_quantity * purchase_price), 0) as stock_value_cost,
                COUNT(CASE WHEN stock_quantity = 0 THEN 1 END) as out_of_stock,
                COUNT(CASE WHEN stock_quantity <= low_stock_alert THEN 1 END) as low_stock
            FROM products
            WHERE is_active = 1
        """
        result = self.db.fetch_one(query) or {}
        return {
            'total_products': int(result.get('total_products') or 0),
            'total_stock_units': int(result.get('total_stock_units') or 0),
            'stock_value_sale': _money(result.get('stock_value_sale')),
            'stock_value_cost': _money(result.get('stock_value_cost')),
            # Legacy key: the sale-price value of stock on hand.
            'total_stock_value': _money(result.get('stock_value_sale')),
            'out_of_stock': int(result.get('out_of_stock') or 0),
            'low_stock': int(result.get('low_stock') or 0),
        }

    def get_stock_value_report(self):
        """Get inventory value report"""
        query = """
            SELECT
                id, name, barcode, stock_quantity, sale_price, purchase_price,
                (stock_quantity * sale_price) as stock_value,
                (stock_quantity * purchase_price) as stock_cost_value
            FROM products
            WHERE is_active = 1
            ORDER BY stock_value DESC
        """
        return self.db.fetch_all(query)
