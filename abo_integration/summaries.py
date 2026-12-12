"""Summaries-only payloads for ABO (Step 9).

ABO receives precomputed dashboard summaries ONLY — aggregate numbers
for a period. Raw rows, customer/staff personal data, images and files
never leave the POS through this layer. Enforcement is a strict
whitelist per summary kind: any unknown or forbidden field raises
``ValueError`` at enqueue time, before anything is queued or sent.
"""

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation

# kind -> {field: type-tag}. Types: money/count (number), text (short).
SUMMARY_SCHEMAS = {
    "daily_sales": {
        "period_date": "date",
        "sales_count": "count",
        "gross_amount": "money",
        "discount_amount": "money",
        "net_amount": "money",
        "due_amount": "money",
        "returns_count": "count",
        "returns_amount": "money",
    },
    "day_end": {
        "period_date": "date",
        "sales_count": "count",
        "net_amount": "money",
        "cash_amount": "money",
        "due_amount": "money",
        "expenses_amount": "money",
        "profit_amount": "money",
    },
    "stock_summary": {
        "period_date": "date",
        "products_count": "count",
        "low_stock_count": "count",
        "out_of_stock_count": "count",
        "stock_value_amount": "money",
    },
    "dashboard": {
        "period_date": "date",
        "today_sales_count": "count",
        "today_net_amount": "money",
        "month_net_amount": "money",
        "total_due_amount": "money",
        "low_stock_count": "count",
        "pending_service_count": "count",
    },
    # Compensating event produced by rollback of an already-sent summary.
    "retraction": {
        "period_date": "date",
        "retracts_key": "text",
        "retracts_kind": "text",
        "reason": "text",
    },
}

# Belt-and-braces: these names are refused in ANY payload, even nested,
# so a future schema edit cannot quietly start leaking personal data.
FORBIDDEN_FIELDS = frozenset({
    "customer", "customer_name", "customer_id", "phone", "mobile",
    "email", "address", "nid", "passport", "password", "token",
    "secret", "image", "photo", "file", "attachment", "items",
    "lines", "rows", "invoice_no", "employee", "employee_name",
    "staff", "user_id", "card_number", "account_number",
})

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MAX_TEXT = 200


def _check_forbidden(obj, path=""):
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).lower() in FORBIDDEN_FIELDS:
                raise ValueError(
                    "field %r is not allowed in an ABO summary "
                    "(summaries only, no personal/raw data)" % key)
            _check_forbidden(value, path + "/" + str(key))
    elif isinstance(obj, (list, tuple)):
        raise ValueError(
            "lists are not allowed in an ABO summary at %s "
            "(aggregate numbers only)" % (path or "/"))


def _coerce(field, tag, value):
    if tag == "date":
        text = str(value)
        if not _DATE_RE.match(text):
            raise ValueError("%s must be YYYY-MM-DD, got %r" % (field, value))
        return text
    if tag == "text":
        text = str(value).strip()
        if not text or len(text) > _MAX_TEXT:
            raise ValueError("%s must be 1-%d chars" % (field, _MAX_TEXT))
        return text
    if tag == "count":
        if isinstance(value, bool):
            raise ValueError("%s must be a count" % field)
        try:
            number = int(value)
        except (TypeError, ValueError):
            raise ValueError("%s must be a count, got %r" % (field, value))
        if number < 0 or str(value).strip() not in (str(number),):
            # reject floats like 1.5 silently truncating
            if not (isinstance(value, float) and value == number):
                raise ValueError("%s must be a whole count, got %r"
                                 % (field, value))
        return number
    if tag == "money":
        if isinstance(value, bool):
            raise ValueError("%s must be an amount" % field)
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise ValueError("%s must be an amount, got %r" % (field, value))
        if not amount.is_finite():
            raise ValueError("%s must be a finite amount" % field)
        # Canonical 2dp string: exact money, no float noise on the wire.
        return str(amount.quantize(Decimal("0.01")))
    raise ValueError("unknown schema tag %r" % tag)


def build_summary(kind, data):
    """Validate + normalise one summary. Returns the payload dict.

    Raises ``ValueError`` for unknown kinds, missing/extra fields, or
    any personal/raw data. The returned payload is exactly what will be
    queued and (in live mode) sent — nothing is added later except the
    envelope (kind, idempotency key, timestamps) in the queue layer.
    """
    schema = SUMMARY_SCHEMAS.get(kind)
    if schema is None:
        raise ValueError("unknown ABO summary kind %r (allowed: %s)"
                         % (kind, ", ".join(sorted(SUMMARY_SCHEMAS))))
    if not isinstance(data, dict):
        raise ValueError("summary data must be a dict")
    _check_forbidden(data)
    extra = sorted(set(data) - set(schema))
    if extra:
        raise ValueError("fields not allowed for %s summary: %s"
                         % (kind, ", ".join(extra)))
    missing = sorted(set(schema) - set(data))
    if missing:
        raise ValueError("missing fields for %s summary: %s"
                         % (kind, ", ".join(missing)))
    return {field: _coerce(field, tag, data[field])
            for field, tag in schema.items()}


def canonical_json(payload):
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def summary_idempotency_key(kind, payload):
    """Deterministic key: same summary content -> same key (dedup).

    A corrected summary for the same period has different content, so
    it gets a new key and supersedes the still-pending old one in the
    queue (see abo_integration.queue.enqueue_summary).
    """
    digest = hashlib.sha256(
        (kind + "\n" + canonical_json(payload)).encode("utf-8")).hexdigest()
    return "abo:%s:%s:%s" % (kind, payload.get("period_date", "-"), digest[:32])
