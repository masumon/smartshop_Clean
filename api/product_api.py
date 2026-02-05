"""Product API"""
from flask import Blueprint, jsonify
from product.product import get_product_manager

product_bp = Blueprint('product', __name__)

@product_bp.route('/products', methods=['GET'])
def get_products():
    products = get_product_manager().get_all_products()
    return jsonify([dict(p) for p in products])
