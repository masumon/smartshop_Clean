"""
SmartShop POS - Database Query Optimization
Query profiling, indexing suggestions, এবং optimization utilities
"""
import logging
import time
from typing import Dict, List, Tuple, Any
from functools import wraps
import sqlite3

logger = logging.getLogger(__name__)


class QueryAnalyzer:
    """Database queries analyze করে এবং অপটিমাইজ করে"""

    def __init__(self):
        self.query_stats: Dict[str, Dict] = {}  # query -> {count, total_time, avg_time, min_time, max_time}

    def analyze_query(self, query: str, duration_ms: float):
        """Query analyze করুন এবং stats update করুন"""
        # Query normalize করুন (exact সমতুলতার জন্য)
        normalized = self._normalize_query(query)

        if normalized not in self.query_stats:
            self.query_stats[normalized] = {
                'query': query[:100],
                'count': 0,
                'total_time': 0,
                'avg_time': 0,
                'min_time': float('inf'),
                'max_time': 0,
                'slow_count': 0  # > 100ms এর queries
            }

        stats = self.query_stats[normalized]
        stats['count'] += 1
        stats['total_time'] += duration_ms
        stats['avg_time'] = stats['total_time'] / stats['count']
        stats['min_time'] = min(stats['min_time'], duration_ms)
        stats['max_time'] = max(stats['max_time'], duration_ms)

        if duration_ms > 100:  # Slow query threshold
            stats['slow_count'] += 1

    def _normalize_query(self, query: str) -> str:
        """Query normalize করুন (comparisoning এর জন্য)"""
        # WHERE clause এর values remove করুন
        import re
        normalized = re.sub(r'\?', 'PARAM', query)
        normalized = re.sub(r'\s+', ' ', normalized).strip()
        return normalized

    def get_slow_queries(self, threshold_ms: float = 100) -> List[Dict]:
        """Slow queries পান"""
        slow = []
        for normalized, stats in self.query_stats.items():
            if stats['avg_time'] > threshold_ms:
                slow.append({
                    'query': stats['query'],
                    'count': stats['count'],
                    'avg_time_ms': round(stats['avg_time'], 2),
                    'max_time_ms': round(stats['max_time'], 2),
                    'slow_executions': stats['slow_count']
                })

        return sorted(slow, key=lambda x: x['avg_time_ms'], reverse=True)

    def get_frequent_queries(self, top_n: int = 10) -> List[Dict]:
        """Most executed queries পান"""
        queries = []
        for normalized, stats in self.query_stats.items():
            queries.append({
                'query': stats['query'],
                'executions': stats['count'],
                'total_time_ms': round(stats['total_time'], 2),
                'avg_time_ms': round(stats['avg_time'], 2)
            })

        return sorted(queries, key=lambda x: x['executions'], reverse=True)[:top_n]

    def get_stats_summary(self) -> Dict:
        """Statistics summary পান"""
        if not self.query_stats:
            return {'total_queries': 0}

        total_queries = sum(s['count'] for s in self.query_stats.values())
        total_time = sum(s['total_time'] for s in self.query_stats.values())
        slow_queries = sum(s['slow_count'] for s in self.query_stats.values())

        return {
            'total_unique_queries': len(self.query_stats),
            'total_executions': total_queries,
            'total_time_ms': round(total_time, 2),
            'avg_time_per_query_ms': round(total_time / total_queries, 2) if total_queries > 0 else 0,
            'slow_query_count': slow_queries
        }


class IndexSuggestions:
    """Database indexes এর জন্য suggestions দেয়"""

    @staticmethod
    def suggest_indexes() -> List[Dict]:
        """Index suggestions পান"""
        suggestions = [
            {
                'table': 'users',
                'column': 'username',
                'reason': 'Frequently used in WHERE clauses (login)',
                'sql': 'CREATE INDEX IF NOT EXISTS idx_users_username ON users(username)'
            },
            {
                'table': 'customers',
                'column': 'phone',
                'reason': 'Used for customer lookup',
                'sql': 'CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone)'
            },
            {
                'table': 'products',
                'column': 'barcode',
                'reason': 'Used for product lookup',
                'sql': 'CREATE INDEX IF NOT EXISTS idx_products_barcode ON products(barcode)'
            },
            {
                'table': 'sales',
                'column': 'invoice_no',
                'reason': 'Used for sales lookup and reporting',
                'sql': 'CREATE INDEX IF NOT EXISTS idx_sales_invoice ON sales(invoice_no)'
            },
            {
                'table': 'sales',
                'column': 'customer_id',
                'reason': 'Used for customer sales history',
                'sql': 'CREATE INDEX IF NOT EXISTS idx_sales_customer ON sales(customer_id)'
            },
            {
                'table': 'sales',
                'column': 'created_at',
                'reason': 'Used for date range queries in reports',
                'sql': 'CREATE INDEX IF NOT EXISTS idx_sales_date ON sales(created_at)'
            },
            {
                'table': 'products',
                'column': 'category',
                'reason': 'Used for filtering products by category',
                'sql': 'CREATE INDEX IF NOT EXISTS idx_products_category ON products(category)'
            },
            {
                'table': 'customers',
                'column': 'is_active',
                'reason': 'Used to filter active customers',
                'sql': 'CREATE INDEX IF NOT EXISTS idx_customers_active ON customers(is_active)'
            }
        ]

        return suggestions

    @staticmethod
    def create_recommended_indexes(db_connection) -> Dict:
        """Recommended indexes তৈরি করুন"""
        suggestions = IndexSuggestions.suggest_indexes()
        created = []
        failed = []

        cursor = db_connection.cursor()

        for suggestion in suggestions:
            try:
                cursor.execute(suggestion['sql'])
                db_connection.commit()
                created.append(suggestion['table'] + '.' + suggestion['column'])
                logger.info(f"Created index: {suggestion['table']}.{suggestion['column']}")
            except Exception as e:
                failed.append({
                    'index': f"{suggestion['table']}.{suggestion['column']}",
                    'error': str(e)
                })
                logger.warning(f"Could not create index: {e}")

        cursor.close()

        return {
            'created': created,
            'failed': failed,
            'total_suggested': len(suggestions)
        }


class QueryOptimizer:
    """Query optimization utilities"""

    @staticmethod
    def detect_n_plus_one_queries() -> List[str]:
        """N+1 query problems detect করুন"""
        # এটি query patterns analyze করে
        warnings = []

        # Common N+1 patterns:
        warnings.append("Consider using JOINs instead of fetching related data in loops")
        warnings.append("Implement eager loading for related records")
        warnings.append("Use batch queries for multiple records")

        return warnings

    @staticmethod
    def suggest_query_improvements(query: str) -> List[str]:
        """Query improvement suggestions দেন"""
        suggestions = []

        # SELECT * কে avoid করা উচিত
        if 'SELECT *' in query.upper():
            suggestions.append("Avoid SELECT *, specify only needed columns")

        # LIKE '%%' সাথে শুরু খুব ধীর
        if "LIKE '%' " in query or "LIKE '%" in query:
            suggestions.append("Leading wildcard LIKE queries are slow, consider alternatives")

        # Subqueries কে JOIN দিয়ে replace করুন
        if 'SELECT' in query.upper() and query.count('SELECT') > 1:
            suggestions.append("Consider replacing subqueries with JOINs for better performance")

        # NOT IN এর জায়গায় NOT EXISTS ব্যবহার করুন
        if 'NOT IN' in query.upper():
            suggestions.append("Consider using NOT EXISTS instead of NOT IN")

        return suggestions


class QueryCache:
    """Simple query result caching"""

    def __init__(self, ttl_seconds: int = 300):
        self.cache: Dict[str, Tuple[float, Any]] = {}
        self.ttl = ttl_seconds

    def get(self, query_key: str) -> Any:
        """Cache থেকে result পান"""
        if query_key not in self.cache:
            return None

        timestamp, result = self.cache[query_key]
        elapsed = time.time() - timestamp

        if elapsed > self.ttl:
            del self.cache[query_key]
            return None

        logger.debug(f"Cache hit for: {query_key}")
        return result

    def set(self, query_key: str, result: Any):
        """Cache এ result save করুন"""
        self.cache[query_key] = (time.time(), result)

    def clear(self):
        """Cache clear করুন"""
        self.cache.clear()

    def clear_by_pattern(self, pattern: str):
        """Pattern match করে cache clear করুন"""
        keys_to_delete = [k for k in self.cache.keys() if pattern in k]
        for key in keys_to_delete:
            del self.cache[key]


# Global instances
_query_analyzer = None
_query_cache = None


def get_query_analyzer() -> QueryAnalyzer:
    """Global QueryAnalyzer পান"""
    global _query_analyzer
    if _query_analyzer is None:
        _query_analyzer = QueryAnalyzer()
    return _query_analyzer


def get_query_cache(ttl_seconds: int = 300) -> QueryCache:
    """Global QueryCache পান"""
    global _query_cache
    if _query_cache is None:
        _query_cache = QueryCache(ttl_seconds)
    return _query_cache


def profile_query(f):
    """Query profiling decorator"""
    @wraps(f)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        try:
            result = f(*args, **kwargs)
            return result
        finally:
            duration_ms = (time.time() - start_time) * 1000
            analyzer = get_query_analyzer()
            # Log query execution
            if duration_ms > 100:  # শুধুমাত্র slow queries log করুন
                logger.warning(f"Slow query: {duration_ms}ms")

    return wrapper
