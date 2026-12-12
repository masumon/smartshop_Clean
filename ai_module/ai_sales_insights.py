"""AI Sales Insights (Step 10).

Thin, honest wrappers over AIAssistant: caller passes the shop's real
aggregated data; without an AI key the result is ``connection_pending``
(never an invented prediction).
"""
import json

from ai_module.ai_assistant import AIAssistant
from ai_module.ai_prompt_templates import render_prompt
from notification_module.external_core import ExternalNetworkError, error_result


def _ask(prompt_name, data, assistant=None):
    ai = assistant or AIAssistant()
    if not ai.is_configured():
        from notification_module.external_core import pending
        return pending('AI sales insights', ai.missing_config())
    prompt = render_prompt(
        prompt_name,
        data=json.dumps(data or {}, ensure_ascii=False, default=str)[:8000])
    try:
        return ai._chat(prompt)
    except ExternalNetworkError:
        return error_result('AI sales insights', 'network unreachable')


def get_sales_prediction(sales_history=None, assistant=None):
    """sales_history: aggregated daily/weekly sales the caller collected."""
    return _ask('sales_prediction', sales_history, assistant)


def get_customer_segmentation(customer_summary=None, assistant=None):
    """customer_summary: aggregated counts/totals, not raw personal data."""
    return _ask('customer_insights', customer_summary, assistant)
