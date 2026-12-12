"""Database Migration Tool.

Idempotent: every implemented migration may run any number of times.
``v1``/``v3`` keep their Step 1 honest ``connection_pending`` result (v1 is
handled by ``db.init_database`` and v3's settings table is owned elsewhere);
``v2`` adds its columns/indexes only when missing, and ``step3``/``latest``
applies the Step 3 foundation (schema_version, audit_log, users auth
columns, lookup indexes) via the same idempotent ``init_database`` path.
"""
import logging

logger = logging.getLogger(__name__)


def _columns(db, table):
    rows = db.fetch_all(f"PRAGMA table_info({table})")
    return {row["name"] for row in rows} if rows else set()


def _add_column_if_missing(db, table, column, definition):
    columns = _columns(db, table)
    if columns and column not in columns:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def run_migration(version, db=None):
    """Run database migration (idempotent). ``db`` is injectable for tests."""
    if version in ("v1", "v3"):
        return {
            "success": False,
            "status": "connection_pending",
            "message": f"Migration {version} is not implemented yet",
        }
    if version not in ("v2", "step3", "latest"):
        return {"success": False, "message": "Invalid migration version"}
    try:
        if db is None:
            from db import get_db

            db = get_db()
        if version == "v2":
            _migration_v2(db)
        else:
            _migration_step3(db)
        logger.info("Migration %s completed successfully", version)
        return {"success": True, "message": f"Migration {version} completed"}
    except Exception as e:
        logger.error(f"Migration {version} failed: {e}")
        return {"success": False, "message": str(e)}


def _migration_v1(db):
    """Initial database setup"""
    logger.info("Running migration v1: Initial setup")
    # Already handled in db.py init_database()
    pass


def _migration_v2(db):
    """Add new columns/indexes (only when missing, so re-runs succeed)."""
    logger.info("Running migration v2: Adding new columns")
    _add_column_if_missing(db, "products", "barcode_type", "TEXT DEFAULT 'EAN13'")
    _add_column_if_missing(db, "customers", "referral_code", "TEXT")
    for statement in (
        "CREATE INDEX IF NOT EXISTS idx_sales_created_at ON sales(created_at)",
        "CREATE INDEX IF NOT EXISTS idx_products_barcode ON products(barcode)",
        "CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone)",
    ):
        try:
            db.execute(statement)
        except Exception as exc:  # partial legacy schema: index target absent
            logger.warning("Skipping %s: %s", statement, exc)


def _migration_v3(db):
    """Future migration"""
    logger.info("Running migration v3: Future enhancements")
    # Placeholder for future migrations
    pass


def _migration_step3(db):
    """Step 3 foundation via db.py's idempotent init/migration path."""
    logger.info("Running migration step3: schema_version/audit_log/indexes")
    db.init_database()


if __name__ == "__main__":
    import sys

    version = sys.argv[1] if len(sys.argv) > 1 else "v1"
    result = run_migration(version)
    print(result["message"])
    sys.exit(0 if result.get("success") else 1)
