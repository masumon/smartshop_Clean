"""Shared core for Step 10 external services (payment / SMS / email / AI /
cloud backup).

Design rules (owner-approved, Step 1 honesty carried forward):
  * Real client code only. Without the owner's own account keys every call
    returns ``status='connection_pending'`` -- never a fake success.
  * Configuration comes from environment variables at call time (the app's
    ``settings`` module loads ``.env`` into the environment when the full
    app runs; these modules deliberately do NOT import ``settings`` so they
    stay usable/testable standalone and never fail on missing app deps).
  * No secret is ever hard-coded, logged, or stored in the offline queue.
    Queue payloads hold only the action data (phone/message/...); handlers
    re-read credentials from the environment when they actually send.
  * Stdlib only (urllib) -- no new dependency for the Windows EXE.
  * Every client accepts an injectable ``transport`` callable so tests can
    exercise the real request/response handling without network access.

Result convention everywhere in Step 10:
    {'success': bool,
     'status': 'ok' | 'connection_pending' | 'queued' | 'error' |
               'unknown' | 'invalid',
     'message': str (Bangla + English), ...provider fields...}
``success`` is True only when the provider itself confirmed the action.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

PENDING_BN = 'সংযোগ বাকি / Connection pending'


class ExternalNetworkError(Exception):
    """The provider could not be reached at all (offline / DNS / timeout).

    Distinct from an HTTP error response: with a network error we do not
    know whether the provider processed the request, which is why payment
    create/execute report ``unknown`` instead of being auto-replayed.
    """


def env(*names, default=''):
    """First non-empty environment variable among ``names``."""
    for name in names:
        value = os.getenv(name, '')
        if value and value.strip():
            return value.strip()
    return default


def env_flag(*names, default=False):
    value = env(*names)
    if not value:
        return default
    return value.lower() in ('1', 'true', 'yes', 'on')


def pending(service, missing=()):
    """Honest 'not connected yet' result. ``missing`` names env vars only,
    never values."""
    message = f'{PENDING_BN}: {service} is not connected yet'
    if missing:
        message += ' (set ' + ', '.join(missing) + ')'
    return {'success': False, 'status': 'connection_pending',
            'message': message, 'missing': list(missing)}


def error_result(service, detail, http_status=None):
    result = {'success': False, 'status': 'error',
              'message': f'{service} error: {detail}'}
    if http_status is not None:
        result['http_status'] = http_status
    return result


def invalid_result(detail):
    return {'success': False, 'status': 'invalid', 'message': detail}


def queued_result(service, queue_id):
    return {'success': False, 'status': 'queued', 'queue_id': queue_id,
            'message': (f'অফলাইন / Offline: {service} queued '
                        f'(#{queue_id}), will send when online')}


def unknown_result(service, detail):
    """Network failed mid-payment: outcome unknown, must be verified with
    the provider before retrying -- never auto-replayed (double charge)."""
    return {'success': False, 'status': 'unknown',
            'message': (f'{service}: network failed ({detail}); payment '
                        'outcome unknown -- verify status before retrying')}


def http_request(method, url, headers=None, json_body=None, form_body=None,
                 raw_body=None, timeout=20):
    """One HTTP call via urllib.

    Returns ``(http_status, parsed_body)`` where parsed_body is a dict/list
    for JSON responses, else text. HTTP error statuses are returned, not
    raised, so callers can surface the provider's own error message.
    Raises ExternalNetworkError when the provider cannot be reached.
    """
    data = None
    hdrs = dict(headers or {})
    if json_body is not None:
        data = json.dumps(json_body).encode('utf-8')
        hdrs.setdefault('Content-Type', 'application/json')
    elif form_body is not None:
        data = urllib.parse.urlencode(form_body).encode('utf-8')
        hdrs.setdefault('Content-Type', 'application/x-www-form-urlencoded')
    elif raw_body is not None:
        data = raw_body if isinstance(raw_body, bytes) else str(raw_body).encode('utf-8')
    hdrs.setdefault('Accept', 'application/json')
    request = urllib.request.Request(url, data=data, headers=hdrs,
                                     method=method.upper())
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, _parse_body(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, _parse_body(exc.read())
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ExternalNetworkError(str(getattr(exc, 'reason', exc))) from exc


def _parse_body(raw):
    if not raw:
        return {}
    text = raw.decode('utf-8', errors='replace')
    try:
        return json.loads(text)
    except ValueError:
        return text


def provider_error_detail(body, fallback='provider rejected the request'):
    """Best-effort human message from a provider error body (no secrets)."""
    if isinstance(body, dict):
        for key in ('errorMessage', 'error_message', 'message', 'error',
                    'statusMessage', 'detail'):
            value = body.get(key)
            if isinstance(value, dict):
                value = value.get('message')
            if value:
                return str(value)[:300]
    if isinstance(body, str) and body.strip():
        return body.strip()[:300]
    return fallback


def valid_amount(amount):
    """Return amount as a positive float rounded to 2dp, or None."""
    try:
        value = round(float(amount), 2)
    except (TypeError, ValueError):
        return None
    return value if value > 0 else None
