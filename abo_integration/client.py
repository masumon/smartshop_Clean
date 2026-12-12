"""ABO API client (Step 9) — push-only, batched, test-mode safe.

* Push only: this client has no GET/poll/read method at all. The POS
  sends summaries when explicitly told to; it never polls ABO.
* One HTTP call per batch (not per item), each item carrying its own
  idempotency key so ABO/the separate API can dedupe a retried batch.
* Test mode cannot touch the real network: without an injected fake
  ``transport`` it returns ``connection_pending``. The real
  ``requests`` transport is used only when the config is fully
  live-ready (mode=live + https URL + token + owner approval).
* Never raises; failures come back as honest status dicts.
"""

import gzip
import hashlib
import json
import logging

from abo_integration.config import MODE_LIVE
from abo_integration.summaries import canonical_json

logger = logging.getLogger(__name__)

BATCH_ENDPOINT = "/pos-summaries/batch"
_MSG_PENDING = ("সংযোগ বাকি / Connection pending: ABO connection is not "
                "configured/approved yet — summaries stay queued locally")


def _default_transport(method, url, json_payload, headers, timeout):
    import requests  # only reached in fully live-ready mode

    resp = requests.request(method, url, json=json_payload,
                            headers=headers, timeout=timeout)
    try:
        body = resp.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {"data": body}
    return resp.status_code, body


def batch_id_for(keys):
    digest = hashlib.sha256("\n".join(sorted(keys)).encode("utf-8")).hexdigest()
    return "abo-batch:" + digest[:32]


def build_batch_payload(rows):
    """Envelope for one batch: summaries + per-item idempotency keys."""
    items = []
    for row in rows:
        items.append({
            "idempotency_key": row["idempotency_key"],
            "kind": row["kind"],
            "period_date": row["period_date"],
            "summary": json.loads(row["payload_json"]),
        })
    return {"batch_id": batch_id_for([i["idempotency_key"] for i in items]),
            "items": items}


def payload_sizes(payload):
    """(raw_bytes, gzipped_bytes) — volume visibility / cap checks."""
    raw = canonical_json(payload).encode("utf-8")
    return len(raw), len(gzip.compress(raw))


class AboClient:
    """``transport(method, url, json_payload, headers) -> (status, dict)``

    Injectable so tests use a fake and no real network is ever touched
    in test mode.
    """

    def __init__(self, config, transport=None):
        self.config = config
        self._injected_transport = transport

    def _transport(self):
        if self._injected_transport is not None:
            return self._injected_transport
        if self.config.mode == MODE_LIVE and self.config.is_live_ready:
            timeout = self.config.timeout
            return lambda m, u, p, h: _default_transport(m, u, p, h, timeout)
        return None  # test/unapproved: real network is refused

    def push_batch(self, rows):
        """Send one batch of queued summary rows. Never raises.

        Returns ``{'success', 'status', 'message', 'sent': [keys],
        'failed': [{'key','error'}], 'batch_id', 'bytes_raw',
        'bytes_gzip'}`` where status is one of ``ok`` /
        ``connection_pending`` / ``partial`` / ``error``.
        """
        rows = list(rows or [])
        if not rows:
            return {"success": True, "status": "ok",
                    "message": "Nothing to send", "sent": [], "failed": [],
                    "batch_id": None, "bytes_raw": 0, "bytes_gzip": 0}
        payload = build_batch_payload(rows)
        raw_bytes, gzip_bytes = payload_sizes(payload)
        keys = [r["idempotency_key"] for r in rows]
        base = {"sent": [], "batch_id": payload["batch_id"],
                "bytes_raw": raw_bytes, "bytes_gzip": gzip_bytes}
        if not self.config.is_configured:
            return dict(base, success=False, status="connection_pending",
                        message=_MSG_PENDING,
                        failed=[{"key": k, "error": "not configured"}
                                for k in keys])
        transport = self._transport()
        if transport is None:
            return dict(base, success=False, status="connection_pending",
                        message=("সংযোগ বাকি / Connection pending: test mode"
                                 " — real ABO network is disabled until"
                                 " live mode is owner-approved"),
                        failed=[{"key": k, "error": "test mode: no network"}
                                for k in keys])
        url = self.config.base_url + BATCH_ENDPOINT
        headers = {"Content-Type": "application/json",
                   "Authorization": "Bearer %s" % self.config.token,
                   "Idempotency-Key": payload["batch_id"],
                   "X-ABO-Mode": self.config.mode}
        try:
            status, body = transport("POST", url, payload, headers)
        except Exception as exc:  # network down, DNS, timeout, ...
            logger.warning("ABO push transport failed: %s", exc)
            return dict(base, success=False, status="connection_pending",
                        message="ABO push could not reach the endpoint: %s"
                                % exc,
                        failed=[{"key": k, "error": str(exc)[:300]}
                                for k in keys])
        if 200 <= status < 300:
            accepted = body.get("accepted") if isinstance(body, dict) else None
            if isinstance(accepted, list):
                sent = [k for k in keys if k in set(accepted)]
                failed = [{"key": k, "error": "not accepted by endpoint"}
                          for k in keys if k not in set(sent)]
            else:
                sent, failed = keys, []
            return dict(base, success=not failed,
                        status="ok" if not failed else "partial",
                        message="%d summary(ies) accepted" % len(sent),
                        sent=sent, failed=failed)
        return dict(base, success=False, status="error",
                    message="HTTP %s from ABO endpoint" % status,
                    failed=[{"key": k, "error": "HTTP %s" % status}
                            for k in keys])
