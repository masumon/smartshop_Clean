"""
SmartShop POS - Structured Logging System
JSON-based structured logging এবং monitoring
"""
import logging
import json
import sys
from datetime import datetime
from typing import Dict, Any, Optional
import settings


class JSONFormatter(logging.Formatter):
    """JSON format এ logs লেখে"""

    def format(self, record: logging.LogRecord) -> str:
        """Log record কে JSON এ convert করুন"""
        log_data = {
            'timestamp': datetime.utcnow().isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage(),
            'module': record.module,
            'function': record.funcName,
            'line': record.lineno,
        }

        # Exception info যোগ করুন যদি থাকে
        if record.exc_info:
            log_data['exception'] = self.formatException(record.exc_info)

        # Extra fields যোগ করুন
        if hasattr(record, 'user_id'):
            log_data['user_id'] = record.user_id
        if hasattr(record, 'request_id'):
            log_data['request_id'] = record.request_id
        if hasattr(record, 'duration'):
            log_data['duration_ms'] = record.duration

        return json.dumps(log_data)


class RequestLogger:
    """API requests log করে"""

    def __init__(self, logger: logging.Logger):
        self.logger = logger

    def log_request(self, method: str, path: str, user_id: Optional[int] = None):
        """Request log করুন"""
        self.logger.info(
            f"Request: {method} {path}",
            extra={'user_id': user_id}
        )

    def log_response(self, method: str, path: str, status_code: int, duration_ms: float,
                     user_id: Optional[int] = None):
        """Response log করুন"""
        log_level = logging.INFO if 200 <= status_code < 400 else logging.WARNING

        self.logger.log(
            log_level,
            f"Response: {method} {path} - {status_code}",
            extra={
                'user_id': user_id,
                'status_code': status_code,
                'duration': duration_ms
            }
        )

    def log_error(self, method: str, path: str, error: str, user_id: Optional[int] = None):
        """Error log করুন"""
        self.logger.error(
            f"Error: {method} {path} - {error}",
            extra={'user_id': user_id}
        )


class DatabaseLogger:
    """Database operations log করে"""

    def __init__(self, logger: logging.Logger):
        self.logger = logger

    def log_query(self, query: str, params: tuple = None, duration_ms: float = 0):
        """Query log করুন"""
        log_msg = f"DB Query: {query[:100]}"  # প্রথম 100 chars

        self.logger.debug(
            log_msg,
            extra={'duration': duration_ms}
        )

    def log_transaction(self, operation: str, success: bool, duration_ms: float = 0):
        """Transaction log করুন"""
        level = logging.INFO if success else logging.ERROR
        self.logger.log(
            level,
            f"Transaction: {operation} - {'Success' if success else 'Failed'}",
            extra={'duration': duration_ms}
        )


class SecurityLogger:
    """নিরাপত্তা-সম্পর্কিত ইভেন্ট log করে"""

    def __init__(self, logger: logging.Logger):
        self.logger = logger

    def log_login(self, username: str, success: bool, ip_address: str = None):
        """Login attempt log করুন"""
        level = logging.INFO if success else logging.WARNING
        self.logger.log(
            level,
            f"Login attempt: {username} - {'Success' if success else 'Failed'}",
            extra={'ip_address': ip_address}
        )

    def log_permission_denied(self, user_id: int, permission: str, resource: str = None):
        """Permission denied log করুন"""
        self.logger.warning(
            f"Permission denied: user={user_id}, permission={permission}, resource={resource}",
            extra={'user_id': user_id}
        )

    def log_suspicious_activity(self, activity: str, user_id: int = None, details: str = None):
        """সন্দেহজনক কার্যকলাপ log করুন"""
        self.logger.warning(
            f"Suspicious activity: {activity} - {details}",
            extra={'user_id': user_id}
        )


class PerformanceLogger:
    """Performance metrics log করে"""

    def __init__(self, logger: logging.Logger):
        self.logger = logger

    def log_slow_query(self, query: str, duration_ms: float, threshold_ms: float = 1000):
        """Slow query log করুন"""
        if duration_ms > threshold_ms:
            self.logger.warning(
                f"Slow query: {query[:100]} - {duration_ms}ms",
                extra={'duration': duration_ms}
            )

    def log_slow_endpoint(self, endpoint: str, duration_ms: float, threshold_ms: float = 500):
        """Slow endpoint log করুন"""
        if duration_ms > threshold_ms:
            self.logger.warning(
                f"Slow endpoint: {endpoint} - {duration_ms}ms",
                extra={'duration': duration_ms}
            )

    def log_metrics(self, metric_name: str, value: float, unit: str = ""):
        """Performance metric log করুন"""
        self.logger.info(
            f"Metric: {metric_name} = {value}{unit}"
        )


def setup_structured_logging():
    """Structured logging setup করুন"""

    # Root logger configure করুন
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG)

    # Console handler (development এর জন্য)
    if settings.is_debug():
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.DEBUG)
        console_handler.setFormatter(JSONFormatter())
        root_logger.addHandler(console_handler)

    # File handler (production এর জন্য)
    try:
        settings.LOGS_DIR.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(
            settings.LOGS_DIR / 'smartshop.log'
        )
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(JSONFormatter())
        root_logger.addHandler(file_handler)

        # Separate error log file
        error_handler = logging.FileHandler(
            settings.LOGS_DIR / 'smartshop_errors.log'
        )
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(JSONFormatter())
        root_logger.addHandler(error_handler)

    except Exception as e:
        logging.warning(f"Could not setup file logging: {e}")


# Logger instances
_request_logger = None
_database_logger = None
_security_logger = None
_performance_logger = None


def get_request_logger() -> RequestLogger:
    """Request logger পান"""
    global _request_logger
    if _request_logger is None:
        _request_logger = RequestLogger(logging.getLogger('smartshop.requests'))
    return _request_logger


def get_database_logger() -> DatabaseLogger:
    """Database logger পান"""
    global _database_logger
    if _database_logger is None:
        _database_logger = DatabaseLogger(logging.getLogger('smartshop.database'))
    return _database_logger


def get_security_logger() -> SecurityLogger:
    """Security logger পান"""
    global _security_logger
    if _security_logger is None:
        _security_logger = SecurityLogger(logging.getLogger('smartshop.security'))
    return _security_logger


def get_performance_logger() -> PerformanceLogger:
    """Performance logger পান"""
    global _performance_logger
    if _performance_logger is None:
        _performance_logger = PerformanceLogger(logging.getLogger('smartshop.performance'))
    return _performance_logger
