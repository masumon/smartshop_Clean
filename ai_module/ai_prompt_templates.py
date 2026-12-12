"""AI Prompt Templates (Step 10).

Bangla-first prompts for the shop owner; data is passed as JSON so the
model answers from the shop's real numbers, never invented ones.
"""

SYSTEM_PROMPT = (
    'You are the AI assistant inside SmartShop POS, a shop in Bangladesh. '
    'Answer in simple Bangla (mix English terms only where natural). '
    'Use ONLY the data provided; if data is missing, say so plainly. '
    'Never invent sales, stock, or customer figures. Be brief and practical.'
)

PROMPTS = {
    'sales_analysis': (
        'Analyze this shop sales data for trends, best/worst items, and '
        'one practical suggestion:\n{data}'),
    'stock_optimization': (
        'From this stock and sales data, say what to reorder, what is '
        'overstocked, and any expiry risk:\n{data}'),
    'customer_insights': (
        'Segment these customers (regular, occasional, due-heavy, '
        'inactive) and suggest one action per group:\n{data}'),
    'sales_prediction': (
        'Predict next 7 days and next 30 days sales from this history. '
        'Give a range and your reasoning, and state uncertainty:\n{data}'),
    'stock_demand': (
        'Predict demand for this product for the next 30 days from its '
        'sales history; suggest a reorder quantity:\n{data}'),
    'recommendation': '{query}',
}


def render_prompt(name, **kwargs):
    template = PROMPTS.get(name, PROMPTS['recommendation'])
    try:
        return template.format(**kwargs)
    except (KeyError, IndexError):
        return template
