"""Customer API"""
from flask import Blueprint, jsonify
from customer.customer import get_customer_manager

customer_bp = Blueprint('customer', __name__)

@customer_bp.route('/customers', methods=['GET'])
def get_customers():
    customers = get_customer_manager().get_all_customers()
    return jsonify([dict(c) for c in customers])
