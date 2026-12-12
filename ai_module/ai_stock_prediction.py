"""AI Stock Prediction (Step 10).

Caller passes the product's real sales history; without an AI key the
result is ``connection_pending`` (never an invented forecast).
"""
import json

from ai_module.ai_assistant import AIAssistant
from ai_module.ai_prompt_templates import render_prompt
from notification_module.external_core import (
    ExternalNetworkError, error_result, pending)


def predict_stock_demand(product_id, sales_history=None, assistant=None):
    ai = assistant or AIAssistant()
    if not ai.is_configured():
        return pending('AI stock prediction', ai.missing_config())
    data = {'product_id': product_id, 'sales_history': sales_history or []}
    prompt = render_prompt(
        'stock_demand',
        data=json.dumps(data, ensure_ascii=False, default=str)[:8000])
    try:
        result = ai._chat(prompt)
    except ExternalNetworkError:
        return error_result('AI stock prediction', 'network unreachable')
    result.setdefault('product_id', product_id)
    return result
