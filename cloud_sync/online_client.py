"""Online client for the separate POS online database/API (Step 8).

The client talks to the online endpoint only. It never raises: any
network failure is returned as a ``connection_pending`` / ``error`` dict
so the sync engine can mark the outbox row failed and retry later, and
the offline POS keeps working.

``transport`` is an injectable callable ``(method, url, json_payload,
headers) -> (status_code, response_dict)`` so tests can fake the network
without any real HTTP. The default transport uses ``requests``.
"""

import logging

logger = logging.getLogger(__name__)


def _default_transport(method, url, json_payload, headers, timeout):
    import requests

    resp = requests.request(method, url, json=json_payload,
                            headers=headers, timeout=timeout)
    try:
        body = resp.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {"data": body}
    return resp.status_code, body


class OnlineClient:
    """Minimal HTTP client for the online POS API.

    ``base_url`` is the online API root, e.g.
    ``https://pos-online.example.com/api/v1`` (no live URL is configured
    by default — the engine reports ``connection_pending`` until the owner
    connects the separate online database/API in a later step).
    """

    def __init__(self, base_url, token=None, transport=None, timeout=10):
        self.base_url = (base_url or "").rstrip("/")
        self.token = token
        self.timeout = timeout
        self.transport = transport or self._transport

    def _transport(self, method, url, json_payload, headers):
        return _default_transport(method, url, json_payload, headers,
                                  self.timeout)

    def _headers(self, idempotency_key=None):
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer %s" % self.token
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def post_batch(self, endpoint, items):
        """Send a batch of outbox items, one HTTP call per item.

        Each item is an outbox row dict (``idempotency_key`` + payload
        stored as ``payload_json`` or a ``payload`` dict). Every call
        carries that item's ``Idempotency-Key`` header so the online side
        can dedupe a retried send. Returns a summary dict and never
        raises::

            {'success': bool, 'sent': [...keys...],
             'failed': [{'key': ..., 'error': ...}, ...],
             'status': 'ok' | 'connection_pending' | 'error' | 'partial',
             'message': ...}
        """
        items = list(items or [])
        if not items:
            return {"success": True, "sent": [], "failed": [],
                    "status": "ok", "message": "Nothing to send"}
        if not self.base_url:
            return {"success": False, "sent": [], "failed": [
                        {"key": _item_key(i), "error": "No online URL configured"}
                        for i in items],
                    "status": "connection_pending",
                    "message": "সংযোগ বাকি / Connection pending: online API URL is not configured yet"}
        url = self.base_url + "/" + endpoint.lstrip("/")
        sent = []
        failed = []
        for item in items:
            key = _item_key(item)
            try:
                status, _body = self.transport(
                    "POST", url, _item_payload(item),
                    self._headers(idempotency_key=key))
            except Exception as exc:  # network down, DNS, timeout, ...
                logger.warning("Online sync transport failed for %s: %s",
                               key, exc)
                failed.append({"key": key, "error": _network_message(exc)})
                continue
            if 200 <= status < 300:
                sent.append(key)
            else:
                failed.append({"key": key,
                               "error": "HTTP %s from online API" % status})
        if failed and not sent:
            return {"success": False, "sent": sent, "failed": failed,
                    "status": _batch_status(failed),
                    "message": "Online sync failed for %d item(s)" % len(failed)}
        if failed:
            return {"success": False, "sent": sent, "failed": failed,
                    "status": "partial",
                    "message": "%d sent, %d failed" % (len(sent), len(failed))}
        return {"success": True, "sent": sent, "failed": [],
                "status": "ok",
                "message": "%d item(s) synced" % len(sent)}


def _item_key(item):
    if isinstance(item, dict):
        return item.get("idempotency_key") or str(item.get("id", ""))
    return str(item)


def _item_payload(item):
    """The JSON body for one outbox item: its stored payload + metadata."""
    import json

    if not isinstance(item, dict):
        return {"value": item}
    payload = item.get("payload")
    if payload is None and item.get("payload_json") is not None:
        try:
            payload = json.loads(item["payload_json"])
        except Exception:
            payload = {"raw": item["payload_json"]}
    return {
        "idempotency_key": item.get("idempotency_key"),
        "entity_type": item.get("entity_type"),
        "entity_id": item.get("entity_id"),
        "payload": payload if payload is not None else {},
    }


def _network_message(exc):
    """Classify a transport exception into a short, user-safe message."""
    name = type(exc).__name__
    if name in ("ConnectionError", "ConnectTimeout", "Timeout",
                "ReadTimeout", "MaxRetryError", "NewConnectionError"):
        return "Connection pending: online API unreachable (%s)" % name
    return "Online sync error: %s" % exc


def _batch_status(failed):
    for entry in failed:
        if "unreachable" in str(entry.get("error", "")):
            return "connection_pending"
    return "error"
