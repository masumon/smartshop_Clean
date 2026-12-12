"""Build ABO summaries from real shop aggregates + manual push entry.

This is the caller the Step 9 layer was missing: it reads aggregate
numbers straight from the live POS tables (never raw rows / personal
data), validates them through ``summaries.build_summary`` and queues
them on the engine. Queueing never sends; sending happens only via an
explicit :func:`push_once_manual` call (or the CLI below), and the
engine's own gates decide what that means: TEST mode by default,
``connection_pending`` while unconfigured/unapproved, live only after
the owner's separate approval. Nothing here can force live mode.

Conventions match ``expense_module.day_end`` (the financial record):
a sale counts for its local calendar day unless cancelled/void/
refunded; ``sales.total_amount`` is already net of the order discount
(and includes tax), so ``gross_amount = net + discount``. Returns
have no return-date column, so returned value is attributed to the
original sale's day, pro-rata per line (the same rule
``sale.sale.return_sale`` refunds by); returned amounts are already
netted out of ``total_amount``.

CLI (manual, owner-run; prints one JSON object, no secrets):

    python -m abo_integration.builder [--day YYYY-MM-DD]
        [--db PATH] [--enqueue-only]

Default: build + enqueue today's summaries, then one explicit push
attempt. While ABO is not configured/approved that push honestly
reports ``connection_pending`` and the summaries stay queued locally.
"""

import argparse
import json
import logging
from datetime import date
from decimal import Decimal

from abo_integration.summaries import build_summary

logger = logging.getLogger(__name__)

_EXCLUDED = ("cancelled", "void", "refunded")
_COUNTED = ("(status IS NULL OR LOWER(status) NOT IN (?, ?, ?))")
_DAY = "date(created_at, 'localtime') = ?"
_PENDING_SERVICE = ("pending", "received", "in_progress", "waiting_parts")

__all__ = ["build_summaries", "enqueue_day_summaries",
           "push_once_manual", "main"]


def _one(db, sql, params=()):
    row = db.fetch_one(sql, params)
    return dict(row) if row else {}


def _num(row, key):
    value = row.get(key)
    return 0 if value is None else value


def build_summaries(db, day=None):
    """Return ``{kind: validated_payload}`` for one day from live tables.

    ``db`` is the shop ``DatabaseManager`` (anything with ``fetch_one``).
    An empty shop yields genuine zeros. Raises ``ValueError`` for a bad
    or future date (via the day-end validator).
    """
    from expense_module.day_end import compute_day_summary

    summary = compute_day_summary(db, day)  # validates + normalises day
    day = summary["date"]

    sales = _one(db,
                 "SELECT COALESCE(SUM(discount), 0) AS discount_total"
                 " FROM sales WHERE " + _DAY + " AND " + _COUNTED,
                 (day, *_EXCLUDED))
    returns = _one(db,
                   "SELECT COUNT(DISTINCT s.id) AS n,"
                   " COALESCE(SUM(CASE WHEN si.quantity > 0 THEN"
                   "  COALESCE(si.returned_quantity, 0) *"
                   "  (si.total_price - COALESCE(si.discount, 0))"
                   "  / si.quantity ELSE 0 END), 0) AS amount"
                   " FROM sale_items si JOIN sales s ON s.id = si.sale_id"
                   " WHERE date(s.created_at, 'localtime') = ?"
                   " AND (s.status IS NULL OR LOWER(s.status)"
                   "      NOT IN (?, ?, ?))"
                   " AND COALESCE(si.returned_quantity, 0) > 0",
                   (day, *_EXCLUDED))
    stock = _one(db,
                 "SELECT COUNT(*) AS products,"
                 " COALESCE(SUM(CASE WHEN stock_quantity > 0"
                 "  AND stock_quantity <= low_stock_alert"
                 "  THEN 1 ELSE 0 END), 0) AS low_stock,"
                 " COALESCE(SUM(CASE WHEN stock_quantity <= 0"
                 "  THEN 1 ELSE 0 END), 0) AS out_of_stock,"
                 " COALESCE(SUM(CASE WHEN stock_quantity > 0"
                 "  THEN stock_quantity * COALESCE(purchase_price, 0)"
                 "  ELSE 0 END), 0) AS stock_value"
                 " FROM products WHERE is_active = 1")
    month = _one(db,
                 "SELECT COALESCE(SUM(total_amount), 0) AS net"
                 " FROM sales WHERE strftime('%Y-%m', created_at,"
                 " 'localtime') = ? AND " + _COUNTED,
                 (day[:7], *_EXCLUDED))
    due = _one(db,
               "SELECT COALESCE(SUM(due_amount), 0) AS total FROM sales"
               " WHERE " + _COUNTED, _EXCLUDED)
    low = _one(db,
               "SELECT COUNT(*) AS n FROM products WHERE is_active = 1"
               " AND stock_quantity <= low_stock_alert")
    services = _one(db,
                    "SELECT COUNT(*) AS n FROM services"
                    " WHERE LOWER(COALESCE(status, 'pending'))"
                    " IN (?, ?, ?, ?)", _PENDING_SERVICE)

    net = summary["total_sales"]
    discount = Decimal(str(_num(sales, "discount_total")))
    return {
        "daily_sales": build_summary("daily_sales", {
            "period_date": day,
            "sales_count": summary["sales_count"],
            "gross_amount": net + discount,
            "discount_amount": discount,
            "net_amount": net,
            "due_amount": summary["due_amount"],
            "returns_count": int(_num(returns, "n")),
            "returns_amount": _num(returns, "amount"),
        }),
        "day_end": build_summary("day_end", {
            "period_date": day,
            "sales_count": summary["sales_count"],
            "net_amount": net,
            "cash_amount": summary["cash_sales"],
            "due_amount": summary["due_amount"],
            "expenses_amount": summary["total_expenses"],
            "profit_amount": summary["profit"],
        }),
        "stock_summary": build_summary("stock_summary", {
            "period_date": day,
            "products_count": int(_num(stock, "products")),
            "low_stock_count": int(_num(stock, "low_stock")),
            "out_of_stock_count": int(_num(stock, "out_of_stock")),
            "stock_value_amount": _num(stock, "stock_value"),
        }),
        "dashboard": build_summary("dashboard", {
            "period_date": day,
            "today_sales_count": summary["sales_count"],
            "today_net_amount": net,
            "month_net_amount": _num(month, "net"),
            "total_due_amount": _num(due, "total"),
            "low_stock_count": int(_num(low, "n")),
            "pending_service_count": int(_num(services, "n")),
        }),
    }


def enqueue_day_summaries(db, day=None, engine=None):
    """Build + queue one day's summaries. Never sends, never raises.

    Returns ``{"success", "status", "day", "results": {kind: result}}``
    where each result is the engine's own honest enqueue result
    (``queued`` / ``duplicate`` / ``sync_disabled`` / ...).
    """
    try:
        summaries = build_summaries(db, day)
    except Exception as exc:  # builder trouble must not break day-end
        logger.warning("ABO summary build failed (nothing queued): %s", exc)
        return {"success": False, "status": "error",
                "message": "Could not build ABO summaries: %s" % exc,
                "day": str(day) if day else date.today().isoformat(),
                "results": {}}
    if engine is None:
        from abo_integration.engine import AboSyncEngine
        db_path = getattr(db, "db_path", None)
        engine = AboSyncEngine(local_db_path=str(db_path)
                               if db_path else None)
        own_engine = True
    else:
        own_engine = False
    try:
        results = {kind: engine.enqueue_summary(kind, payload)
                   for kind, payload in summaries.items()}
    finally:
        if own_engine:
            engine.close()
    queued = sum(1 for r in results.values() if r.get("success"))
    return {"success": queued == len(results),
            "status": "queued" if queued == len(results) else "partial",
            "message": "%d/%d ABO summaries queued locally"
                       % (queued, len(results)),
            "day": summaries["daily_sales"]["period_date"],
            "results": results}


def push_once_manual(db=None, day=None, engine=None, enqueue_first=True):
    """Manual entry point: (optionally) queue one day, then ONE push.

    TEST mode / unconfigured is the default and stays honest:
    ``push.status == 'connection_pending'`` with work kept queued.
    Live sending still needs the engine's full owner-approval gate;
    this function adds no way around it. Never raises.
    """
    own_db = own_engine = False
    try:
        if db is None:
            from db import get_db
            db = get_db()
        if engine is None:
            from abo_integration.engine import AboSyncEngine
            db_path = getattr(db, "db_path", None)
            engine = AboSyncEngine(local_db_path=str(db_path)
                                   if db_path else None)
            own_engine = True
        result = {}
        if enqueue_first:
            result["enqueue"] = enqueue_day_summaries(
                db, day=day, engine=engine)
        result["push"] = engine.push_once()
        result["success"] = bool(result["push"].get("success"))
        result["status"] = result["push"].get("status")
        return result
    except Exception as exc:  # manual entry must report, not crash
        logger.warning("ABO manual push failed (local data kept): %s", exc)
        return {"success": False, "status": "error",
                "message": "ABO manual push failed: %s" % exc}
    finally:
        if own_engine and engine is not None:
            engine.close()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Queue today's ABO summaries and attempt one "
                    "explicit push (TEST mode / connection_pending "
                    "until the owner approves live).")
    parser.add_argument("--day", default=None,
                        help="YYYY-MM-DD (default: today)")
    parser.add_argument("--db", default=None,
                        help="shop DB path (default: configured DB)")
    parser.add_argument("--enqueue-only", action="store_true",
                        help="queue summaries without a push attempt")
    args = parser.parse_args(argv)

    from db import DatabaseManager, get_db
    db = DatabaseManager(db_path=args.db) if args.db else get_db()
    if args.enqueue_only:
        result = enqueue_day_summaries(db, day=args.day)
    else:
        result = push_once_manual(db=db, day=args.day)
    print(json.dumps(result, ensure_ascii=False, default=str))
    return 0 if result.get("status") in (
        "queued", "ok", "connection_pending", "sync_disabled",
        "rate_limited", "partial") else 1


if __name__ == "__main__":
    raise SystemExit(main())
