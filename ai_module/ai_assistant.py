"""AI Assistant (Step 10) -- real OpenAI-compatible chat client.

Works with OpenAI and any OpenAI-compatible endpoint (the owner picks
provider/model and supplies his own key; nothing hard-coded):
    AI_API_KEY     provider API key
    AI_BASE_URL    default https://api.openai.com/v1
    AI_MODEL       default gpt-4o-mini
    AI_ENABLED / FEATURE_AI_ENABLED   optional explicit on/off;
                   when set to false, calls return connection_pending
                   even if a key exists (owner master switch).

Without a key every call returns ``connection_pending``. When configured
but offline, ``get_recommendation`` is stored in the offline queue
(``status='queued'``) and answered when back online -- the answer is
never fabricated locally. Shop data sent to the provider is only what
the caller passes in; callers should pass aggregates, not raw customer
personal data.
"""
import json

from ai_module.ai_prompt_templates import SYSTEM_PROMPT, render_prompt
from notification_module.external_core import (
    ExternalNetworkError, env, env_flag, error_result, http_request,
    invalid_result, pending, provider_error_detail, queued_result)
from notification_module import external_queue


class AIAssistant:
    def __init__(self, transport=None, queue_db_path=None):
        self.transport = transport or http_request
        self.queue_db_path = queue_db_path
        self.api_key = env('AI_API_KEY')
        self.base_url = env('AI_BASE_URL',
                            default='https://api.openai.com/v1').rstrip('/')
        self.model = env('AI_MODEL', default='gpt-4o-mini')
        # Explicit off switch wins; unset means "on if key present".
        switch = env('AI_ENABLED', 'FEATURE_AI_ENABLED')
        self.switch_on = True if not switch else env_flag(
            'AI_ENABLED', 'FEATURE_AI_ENABLED')

    def missing_config(self):
        missing = []
        if not self.api_key:
            missing.append('AI_API_KEY')
        if not self.switch_on:
            missing.append('AI_ENABLED=true')
        return missing

    def is_configured(self):
        return bool(self.api_key) and self.switch_on

    @property
    def enabled(self):
        return self.is_configured()

    def _chat(self, user_prompt):
        """One chat-completions call. Returns result dict; raises
        ExternalNetworkError when offline (caller decides queue/error)."""
        status, body = self.transport(
            'POST', f'{self.base_url}/chat/completions',
            headers={'Authorization': f'Bearer {self.api_key}'},
            json_body={'model': self.model,
                       'messages': [
                           {'role': 'system', 'content': SYSTEM_PROMPT},
                           {'role': 'user', 'content': user_prompt}],
                       'temperature': 0.3})
        if status == 200 and isinstance(body, dict):
            choices = body.get('choices') or []
            if choices:
                text = (choices[0].get('message') or {}).get('content', '')
                if text:
                    return {'success': True, 'status': 'ok',
                            'model': body.get('model', self.model),
                            'answer': text.strip(),
                            'usage': body.get('usage'),
                            'message': 'AI answer received'}
        return error_result('AI', provider_error_detail(body), status)

    def get_recommendation(self, query, queue_if_offline=True):
        if not str(query or '').strip():
            return invalid_result('AI query is empty')
        if not self.is_configured():
            return pending('AI', self.missing_config())
        try:
            return self._chat(render_prompt('recommendation', query=query))
        except ExternalNetworkError:
            if not queue_if_offline:
                return error_result('AI', 'network unreachable')
            queue_id = external_queue.enqueue(
                'ai_request', {'query': str(query)},
                db_path=self.queue_db_path)
            return queued_result('AI request', queue_id)

    def analyze_sales(self, data, queue_if_offline=False):
        if not self.is_configured():
            return pending('AI', self.missing_config())
        prompt = render_prompt(
            'sales_analysis',
            data=json.dumps(data, ensure_ascii=False, default=str)[:8000])
        try:
            return self._chat(prompt)
        except ExternalNetworkError:
            return error_result('AI', 'network unreachable')


_ai_assistant = None


def get_ai_assistant():
    global _ai_assistant
    if _ai_assistant is None:
        _ai_assistant = AIAssistant()
    return _ai_assistant
