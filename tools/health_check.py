"""System Health Check"""
import os
from db import get_db
import settings

def check_database_connection():
    """Check if database is accessible"""
    try:
        db = get_db()
        db.fetch_one("SELECT 1")
        return {'status': 'ok', 'message': 'Database connection successful'}
    except Exception as e:
        return {'status': 'error', 'message': str(e)}

def check_file_permissions():
    """Check file and directory permissions"""
    issues = []
    
    # Check database file
    if not os.path.exists(settings.DATABASE_PATH):
        issues.append(f"Database file not found: {settings.DATABASE_PATH}")
    elif not os.access(settings.DATABASE_PATH, os.W_OK):
        issues.append(f"Database file not writable: {settings.DATABASE_PATH}")
    
    # Check logs directory
    if not os.path.exists(settings.LOGS_DIR):
        issues.append(f"Logs directory not found: {settings.LOGS_DIR}")
    
    return {
        'status': 'ok' if not issues else 'warning',
        'issues': issues
    }

def check_disk_space():
    """Check available disk space"""
    try:
        import shutil
        total, used, free = shutil.disk_usage("/")
        free_gb = free // (2**30)
        
        if free_gb < 1:
            return {'status': 'warning', 'message': f'Low disk space: {free_gb}GB free'}
        else:
            return {'status': 'ok', 'message': f'Disk space: {free_gb}GB free'}
    except Exception as e:
        return {'status': 'error', 'message': str(e)}

def run_health_check():
    """Run complete system health check"""
    results = {
        'database': check_database_connection(),
        'permissions': check_file_permissions(),
        'disk_space': check_disk_space()
    }
    
    overall_status = 'ok'
    for check, result in results.items():
        if result['status'] == 'error':
            overall_status = 'error'
            break
        elif result['status'] == 'warning' and overall_status == 'ok':
            overall_status = 'warning'
    
    results['overall_status'] = overall_status
    return results

if __name__ == '__main__':
    print("Running system health check...\n")
    results = run_health_check()
    
    print(f"Overall Status: {results['overall_status'].upper()}\n")
    
    for check, result in results.items():
        if check != 'overall_status':
            print(f"{check.upper()}: {result['status']}")
            print(f"  {result.get('message', '')}")
            if 'issues' in result:
                for issue in result['issues']:
                    print(f"  - {issue}")
            print()
