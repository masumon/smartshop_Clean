"""Conflict resolver (Step 8).

Rules for what happens when the same record exists locally and online
with different content. The POS is offline-first, so local data is never
silently thrown away, and a sale is never deleted or rewritten by an
older copy of itself.

``resolve_sale(local, remote)`` returns one of:

* ``'duplicate'`` — same ``idempotency_key`` and same payload: drop the
  extra copy, nothing to do.
* ``'keep_local'`` — the local copy wins (it is newer, or it is a
  paid/closed sale and the remote copy is older).
* ``'keep_remote'`` — the remote copy wins (it is newer and does not
  overwrite a paid/closed local sale with an older one).
* ``'merge'`` — same ``updated_at`` and different payloads: combine the
  fields (local wins on a scalar clash), keep both line sets.

Stock is reconciled by *events*, never by absolute values: the sum of
``stock_movements`` (purchases, sales, adjustments, returns) wins over
any absolute ``stock_quantity`` snapshot. Price changes never alter past
sales — a sale keeps the price it was made at.
"""

import copy
import logging

logger = logging.getLogger(__name__)

# Sale states after which the record is final and must never be
# overwritten by an older copy.
FINAL_SALE_STATES = ("paid", "closed", "completed")


def _payload(record):
    if isinstance(record, dict):
        return record.get("payload") or record
    return record or {}


def _updated_at(record):
    if isinstance(record, dict):
        return str(record.get("updated_at") or "")
    return ""


def _same_payload(local, remote):
    return _payload(local) == _payload(remote)


def resolve_sale(local, remote):
    """Decide the fate of one sale that exists on both sides.

    ``local``/``remote`` are dicts with at least ``idempotency_key``,
    ``payload`` (or the sale fields directly), ``updated_at`` (ISO
    string) and optionally ``status``. Returns ``'duplicate'``,
    ``'keep_local'``, ``'keep_remote'`` or ``'merge'``.
    """
    local = local or {}
    remote = remote or {}
    if not local:
        return "keep_remote"
    if not remote:
        return "keep_local"

    local_key = local.get("idempotency_key")
    remote_key = remote.get("idempotency_key")
    if local_key and local_key == remote_key and _same_payload(local, remote):
        return "duplicate"

    local_final = str(local.get("status", "")).lower() in FINAL_SALE_STATES
    remote_final = str(remote.get("status", "")).lower() in FINAL_SALE_STATES
    local_ts = _updated_at(local)
    remote_ts = _updated_at(remote)

    if local_ts and remote_ts and local_ts != remote_ts:
        if local_ts > remote_ts:
            # Never let an older remote copy overwrite a final local sale.
            if local_final:
                logger.info("Sync conflict sale %s: keep local (paid/closed, newer)",
                            local.get("id") or local.get("sale_id"))
            return "keep_local"
        # Remote is newer — but never overwrite a final local sale with it
        # unless the remote copy is itself final and newer.
        if local_final and not remote_final:
            logger.info("Sync conflict sale %s: keep local (paid/closed local"
                        " sale, remote is older state)",
                        local.get("id") or local.get("sale_id"))
            return "keep_local"
        logger.info("Sync conflict sale %s: keep remote (newer %s > %s)",
                    local.get("id") or local.get("sale_id"), remote_ts, local_ts)
        return "keep_remote"

    if local_ts == remote_ts and not _same_payload(local, remote):
        # Same timestamp, different content: merge instead of picking a
        # loser. Local wins on scalar clashes; line items union by id.
        logger.info("Sync conflict sale %s: merge (same updated_at)",
                    local.get("id") or local.get("sale_id"))
        return "merge"

    # No usable timestamps: keep the local (offline-first) copy and log it.
    logger.info("Sync conflict sale %s: keep local (no newer remote)",
                local.get("id") or local.get("sale_id"))
    return "keep_local"


def merge_sale(local, remote):
    """Combine two same-timestamp sale copies (see ``resolve_sale``).

    Scalar fields: local wins. ``items``/``lines`` lists: union by
    ``product_id`` (local row wins on a clash). The result keeps the
    local price on every past line — price changes never alter past sales.
    """
    merged = copy.deepcopy(_payload(remote))
    merged.update(copy.deepcopy(_payload(local)))
    for list_key in ("items", "lines"):
        local_items = _payload(local).get(list_key)
        remote_items = _payload(remote).get(list_key)
        if isinstance(local_items, list) or isinstance(remote_items, list):
            by_product = {}
            for row in (remote_items or []) + (local_items or []):
                if isinstance(row, dict) and "product_id" in row:
                    by_product[row["product_id"]] = row
                else:
                    by_product[id(row)] = row
            merged[list_key] = list(by_product.values())
    return merged


def resolve_stock(local_movements, remote_movements):
    """Reconcile stock by events.

    ``local_movements``/``remote_movements`` are lists of movement dicts
    with ``id`` (or ``movement_id``), ``product_id`` and ``quantity``
    (signed delta). Movements seen on both sides (same id) count once.
    Returns ``{'stock': <summed quantity>, 'method': 'events',
    'movement_count': n}`` — the summed event quantity wins over any
    absolute stock snapshot.
    """
    seen = {}
    for movement in list(local_movements or []) + list(remote_movements or []):
        if not isinstance(movement, dict):
            continue
        key = movement.get("id", movement.get("movement_id"))
        if key is None:
            key = ("noid", len(seen))
        seen[key] = movement
    total = 0
    for movement in seen.values():
        try:
            total += int(movement.get("quantity", 0))
        except (TypeError, ValueError):
            continue
    return {"stock": total, "method": "events",
            "movement_count": len(seen)}


def resolve_price_change(old_price, new_price, sale_price):
    """A price change never alters a past sale: the sale keeps its price."""
    return sale_price


def resolve_conflicts(local_data, remote_data):
    """Legacy helper kept for compatibility: local data wins by default.

    New code should use ``resolve_sale`` / ``resolve_stock`` instead.
    """
    return local_data
