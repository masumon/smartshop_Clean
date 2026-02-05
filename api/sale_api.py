"""Sale API"""
from flask import Blueprint, request, jsonify
from sale.sale import get_sale_manager

sale_bp = Blueprint('sale', __name__)

@sale_bp.route('/sales', methods=['POST'])
def create_sale():
    data = request.json
    result = get_sale_manager().create_sale(**data)
    return jsonify(result)
