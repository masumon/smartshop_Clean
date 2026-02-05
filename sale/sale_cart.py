"""SmartShop POS - Sale Cart"""
class SaleCart:
    def __init__(self):
        self.items = []
    
    def add_item(self, product_id, product_name, unit_price, quantity=1):
        for item in self.items:
            if item['product_id'] == product_id:
                item['quantity'] += quantity
                item['total_price'] = item['quantity'] * item['unit_price']
                return
        
        self.items.append({
            'product_id': product_id,
            'product_name': product_name,
            'unit_price': unit_price,
            'quantity': quantity,
            'total_price': unit_price * quantity,
            'discount': 0
        })
    
    def remove_item(self, product_id):
        self.items = [item for item in self.items if item['product_id'] != product_id]
    
    def update_quantity(self, product_id, quantity):
        for item in self.items:
            if item['product_id'] == product_id:
                item['quantity'] = quantity
                item['total_price'] = item['quantity'] * item['unit_price']
                break
    
    def clear(self):
        self.items = []
    
    def get_total(self):
        return sum(item['total_price'] for item in self.items)
    
    def get_items(self):
        return self.items
