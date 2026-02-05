"""Database Migration Tool"""
from db import get_db
import logging

logger = logging.getLogger(__name__)

def run_migration(version):
    """Run database migration"""
    db = get_db()
    
    migrations = {
        'v1': _migration_v1,
        'v2': _migration_v2,
        'v3': _migration_v3
    }
    
    if version in migrations:
        try:
            migrations[version](db)
            logger.info(f"Migration {version} completed successfully")
            return {'success': True, 'message': f'Migration {version} completed'}
        except Exception as e:
            logger.error(f"Migration {version} failed: {e}")
            return {'success': False, 'message': str(e)}
    else:
        return {'success': False, 'message': 'Invalid migration version'}

def _migration_v1(db):
    """Initial database setup"""
    logger.info("Running migration v1: Initial setup")
    # Already handled in db.py init_database()
    pass

def _migration_v2(db):
    """Add new columns"""
    logger.info("Running migration v2: Adding new columns")
    db.execute("ALTER TABLE products ADD COLUMN barcode_type TEXT DEFAULT 'EAN13'")

def _migration_v3(db):
    """Future migration"""
    logger.info("Running migration v3: Future enhancements")
    # Placeholder for future migrations
    pass

if __name__ == '__main__':
    import sys
    version = sys.argv[1] if len(sys.argv) > 1 else 'v1'
    result = run_migration(version)
    print(result['message'])
