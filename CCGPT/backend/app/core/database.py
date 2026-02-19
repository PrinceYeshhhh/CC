"""
Database configuration and session management with scaling optimizations
"""

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker
import redis
import asyncio
import time
from typing import Generator, List, Optional
from contextlib import asynccontextmanager
import structlog
from app.core.config import settings
import os

logger = structlog.get_logger()

# Enhanced PostgreSQL Database Configuration
# Pool and timeouts are configurable via settings (DB_POOL_SIZE, DB_MAX_OVERFLOW, etc.)
def create_database_engine(url: str, is_read_replica: bool = False):
    """Create optimized database engine with connection pooling and no connection leaks."""
    # SQLite lightweight configuration for local/dev smoke tests
    if url.startswith("sqlite"):
        sqlite_config = {
            'echo': settings.ENVIRONMENT == "development",
            'connect_args': {
                'check_same_thread': False,
            },
        }
        return create_engine(url, **sqlite_config)

    # PostgreSQL: use configurable pool limits to avoid exhausting DB connections
    pool_size = getattr(settings, "DB_POOL_SIZE", 50)
    max_overflow = getattr(settings, "DB_MAX_OVERFLOW", 30)
    pool_timeout = getattr(settings, "DB_POOL_TIMEOUT", 60)
    pool_recycle = getattr(settings, "DB_POOL_RECYCLE", 1800)
    if is_read_replica:
        pool_size = min(pool_size, 50)
        max_overflow = min(max_overflow, 30)

    config = {
        'pool_size': pool_size,
        'max_overflow': max_overflow,
        'pool_timeout': pool_timeout,
        'pool_recycle': pool_recycle,
        'pool_pre_ping': True,  # Verify connections before use; avoids stale connections
        'echo': settings.ENVIRONMENT == "development",
        'connect_args': {
            'application_name': 'customercaregpt',
            'connect_timeout': 10,
            'command_timeout': 30,
            'server_side_cursors': False,
            'options': '-c default_transaction_isolation=read committed'
        }
    }

    if is_read_replica:
        config['connect_args']['options'] = '-c statement_timeout=30000'  # 30s timeout for reads

    return create_engine(url, **config)

# Primary write database
write_engine = create_database_engine(settings.DATABASE_URL, is_read_replica=False)
# Expose a conventional name for compatibility with tests/imports
engine = write_engine
WriteSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=write_engine)
# Backwards-compatibility alias expected by older tests/imports
SessionLocal = WriteSessionLocal

# Read replicas (if configured)
read_engines = []
if hasattr(settings, 'READ_REPLICA_URLS') and settings.READ_REPLICA_URLS:
    for replica_url in settings.READ_REPLICA_URLS:
        read_engine = create_database_engine(replica_url, is_read_replica=True)
        read_engines.append(read_engine)

# Fallback to write engine if no read replicas
if not read_engines:
    read_engines = [write_engine]

ReadSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=read_engines[0])

Base = declarative_base()

# Mock Redis client for when Redis is not available
class MockRedisClient:
    """Mock Redis client that stores data in memory for testing"""
    
    def __init__(self):
        self.data = {}
        self.hash_data = {}
    
    def ping(self):
        return True
    
    def get(self, key):
        return self.data.get(key)
    
    def set(self, key, value, ex=None):
        self.data[key] = value
        return True
    
    def delete(self, key):
        if key in self.data:
            del self.data[key]
        if key in self.hash_data:
            del self.hash_data[key]
        return 1
    
    def exists(self, key):
        return key in self.data or key in self.hash_data
    
    def expire(self, key, time):
        return True
    
    # Add setex used by CSRF middleware
    def setex(self, key, time, value):
        self.data[key] = value
        return True
    
    def zadd(self, name, mapping):
        return 0
    
    def zremrangebyscore(self, name, min_score, max_score):
        return 0
    
    def zcard(self, name):
        return 0

    # Set operations used by token revocation service
    def sadd(self, name, *values):
        return 1
    def srem(self, name, *values):
        return 1
    def smembers(self, name):
        return set()
    
    def hgetall(self, name):
        return self.hash_data.get(name, {})
    
    def hset(self, name, mapping=None, **kwargs):
        if name not in self.hash_data:
            self.hash_data[name] = {}
        
        if mapping:
            self.hash_data[name].update(mapping)
        
        if kwargs:
            self.hash_data[name].update(kwargs)
        
        return len(self.hash_data[name])

    # Minimal pipeline implementation used by rate limiting middleware
    class _Pipeline:
        def __init__(self, parent):
            self.parent = parent
            self.commands = []
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc, tb):
            return False
        def incr(self, key):
            self.commands.append(("incr", key))
            return self
        def expire(self, key, seconds):
            self.commands.append(("expire", key, seconds))
            return self
        def zremrangebyscore(self, key, min_score, max_score):
            self.commands.append(("zremrangebyscore", key, min_score, max_score))
            return self
        def zcard(self, key):
            self.commands.append(("zcard", key))
            return self
        def zadd(self, key, mapping):
            self.commands.append(("zadd", key, mapping))
            return self
        def execute(self):
            # Return mock results matching redis-py behavior
            results = []
            for cmd in self.commands:
                if cmd[0] == "incr":
                    results.append(1)
                elif cmd[0] == "expire":
                    results.append(True)
                elif cmd[0] == "zadd":
                    results.append(1)
                elif cmd[0] == "zremrangebyscore":
                    results.append(0)
                elif cmd[0] == "zcard":
                    results.append(0)
            self.commands.clear()
            return results

    def pipeline(self):
        return MockRedisClient._Pipeline(self)

    def publish(self, channel, message):
        # No-op publish for tests
        return 1

    # Convenience passthroughs for code that expects pipeline methods directly on client
    def zadd(self, name, mapping):
        return 1

    def zremrangebyscore(self, name, min_score, max_score):
        return 0
    
    def hgetall(self, name):
        return {}
    
    def hset(self, name, mapping=None, **kwargs):
        return 1
    
    def delete(self, *names):
        return 1
    
    def expire(self, name, time):
        return True

    # Add missing decrement for tests using websocket cleanup
    def decr(self, key):
        try:
            current = int(self.data.get(key, 0))
        except Exception:
            current = 0
        new_val = max(0, current - 1)
        self.data[key] = new_val
        return new_val

    # Add keys pattern matching used by CSRF service cleanup
    def keys(self, pattern: str):
        try:
            import fnmatch
            return [k for k in list(self.data.keys()) if fnmatch.fnmatch(k, pattern)]
        except Exception:
            return []

# Enhanced Redis Configuration
class RedisManager:
    def __init__(self):
        self.redis_client = None
        self.redis_available = False
        
        # In testing, avoid real Redis connections and use mock client
        if os.getenv("TESTING") == "true" or os.getenv("ENVIRONMENT") in {"testing", "test"}:
            self.redis_client = MockRedisClient()
            self.redis_available = False
            logger.info("Redis manager initialized in testing mode (mock client)")
            return

        # Fast-fail in development: fewer retries, shorter timeouts for quick mock fallback
        is_dev = os.getenv("ENVIRONMENT", "development").lower() == "development"
        connect_timeout = 1.5 if is_dev else 3.0
        max_retries = 1 if is_dev else 3
        retry_delay = 0.2 if is_dev else 1.0

        try:
            self.redis_url = settings.REDIS_URL
            if settings.REDIS_PASSWORD:
                self.redis_url = self.redis_url.replace("redis://", f"redis://:{settings.REDIS_PASSWORD}@")
            
            # Connection pool configuration with enhanced settings
            self.connection_pool = redis.ConnectionPool.from_url(
                self.redis_url,
                max_connections=100,
                retry_on_timeout=True,
                socket_keepalive=True,
                socket_keepalive_options={
                    1: 1,  # TCP_KEEPIDLE
                    2: 3,  # TCP_KEEPINTVL
                    3: 5,  # TCP_KEEPCNT
                },
                socket_timeout=2.0,
                socket_connect_timeout=connect_timeout,
                decode_responses=True,
                health_check_interval=30,
                retry_on_error=[redis.ConnectionError, redis.TimeoutError]
            )
            
            self.redis_client = redis.Redis(connection_pool=self.connection_pool)
            self._connect_retries = max_retries
            self._connect_retry_delay = retry_delay
            # Connection verification with retry is done in async connect() to avoid blocking event loop
        except Exception as e:
            logger.warning(f"Redis not available, using enhanced fallback: {str(e)}")
            self.redis_available = False
            self.redis_client = MockRedisClient()
            self._connect_retries = 0
            self._connect_retry_delay = 0

    async def connect(self) -> None:
        """Non-blocking connection verification with async retry. Call from app lifespan."""
        if self.redis_client is None or isinstance(self.redis_client, MockRedisClient):
            return
        if getattr(self, "_connect_retries", 0) == 0:
            return
        max_retries = self._connect_retries
        retry_delay = self._connect_retry_delay
        for attempt in range(max_retries):
            try:
                self.redis_client.ping()
                self.redis_available = True
                logger.info("Redis connection established successfully")
                return
            except (redis.ConnectionError, redis.TimeoutError) as e:
                if attempt < max_retries - 1:
                    logger.warning(f"Redis connection attempt {attempt + 1} failed, retrying: {str(e)}")
                    await asyncio.sleep(retry_delay)
                else:
                    logger.warning(f"Redis not available after {max_retries} attempts, using enhanced fallback: {str(e)}")
                    self.redis_available = False
                    self.redis_client = MockRedisClient()
                    return

    def get_client(self):
        return self.redis_client
    
    async def health_check(self) -> bool:
        """Check Redis health"""
        try:
            self.redis_client.ping()
            return True
        except Exception as e:
            logger.error("Redis health check failed", error=str(e))
            return False

redis_manager = RedisManager()

# Database connection management
class DatabaseManager:
    def __init__(self):
        self.write_engine = write_engine
        self.read_engines = read_engines
        self.current_read_engine = 0
        self._read_engines_lock = asyncio.Lock()
        self._connection_stats = {
            'total_connections': 0,
            'active_connections': 0,
            'idle_connections': 0,
            'failed_connections': 0,
            'last_health_check': None
        }
    
    def get_write_session(self):
        """Get write database session"""
        return WriteSessionLocal()
    
    def get_read_session(self):
        """Get read database session (round-robin)"""
        return ReadSessionLocal()
    
    async def get_read_session_async(self):
        """Get read database session with load balancing"""
        async with self._read_engines_lock:
            engine = self.read_engines[self.current_read_engine]
            self.current_read_engine = (self.current_read_engine + 1) % len(self.read_engines)
        
        return sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    
    def get_connection_stats(self) -> dict:
        """Get current connection pool statistics"""
        try:
            # Get write engine stats
            write_pool = self.write_engine.pool
            stats = {
                'write_db': {
                    'size': write_pool.size(),
                    'checked_in': write_pool.checkedin(),
                    'checked_out': write_pool.checkedout(),
                    'overflow': write_pool.overflow(),
                    'invalid': write_pool.invalid()
                },
                'read_dbs': []
            }
            
            # Get read engine stats
            for i, engine in enumerate(self.read_engines):
                read_pool = engine.pool
                stats['read_dbs'].append({
                    'index': i,
                    'size': read_pool.size(),
                    'checked_in': read_pool.checkedin(),
                    'checked_out': read_pool.checkedout(),
                    'overflow': read_pool.overflow(),
                    'invalid': read_pool.invalid()
                })
            
            return stats
        except Exception as e:
            logger.error("Failed to get connection stats", error=str(e))
            return {}
    
    def cleanup_connections(self):
        """Clean up invalid connections and reset pool"""
        try:
            # Cleanup write engine
            write_pool = self.write_engine.pool
            invalid_count = write_pool.invalid()
            if invalid_count > 0:
                logger.warning(f"Cleaning up {invalid_count} invalid write connections")
                write_pool.recreate()
            
            # Cleanup read engines
            for i, engine in enumerate(self.read_engines):
                read_pool = engine.pool
                invalid_count = read_pool.invalid()
                if invalid_count > 0:
                    logger.warning(f"Cleaning up {invalid_count} invalid read connections from engine {i}")
                    read_pool.recreate()
            
            logger.info("Connection cleanup completed")
        except Exception as e:
            logger.error("Connection cleanup failed", error=str(e))
    
    def monitor_connections(self):
        """Monitor connection health and perform maintenance"""
        try:
            stats = self.get_connection_stats()
            
            # Check for connection issues
            write_db = stats.get('write_db', {})
            if write_db.get('invalid', 0) > 5:  # More than 5 invalid connections
                logger.warning("High number of invalid write connections detected")
                self.cleanup_connections()
            
            # Check read databases
            for read_db in stats.get('read_dbs', []):
                if read_db.get('invalid', 0) > 5:
                    logger.warning(f"High number of invalid read connections detected in engine {read_db.get('index', 'unknown')}")
                    self.cleanup_connections()
                    break
            
            # Update metrics
            from app.utils.metrics import metrics_collector
            total_active = write_db.get('checked_out', 0) + sum(rd.get('checked_out', 0) for rd in stats.get('read_dbs', []))
            total_idle = write_db.get('checked_in', 0) + sum(rd.get('checked_in', 0) for rd in stats.get('read_dbs', []))
            metrics_collector.set_database_connections(total_active, total_idle)
            
        except Exception as e:
            logger.error("Connection monitoring failed", error=str(e))
    
    async def health_check(self) -> dict:
        """Check database health with detailed diagnostics"""
        health_status = {
            'write_db': False,
            'read_dbs': [],
            'overall': False,
            'connection_stats': {},
            'response_times': {}
        }
        
        # Check write database
        try:
            start_time = time.time()
            with self.get_write_session() as db:
                db.execute(text("SELECT 1"))
                response_time = (time.time() - start_time) * 1000
                health_status['write_db'] = True
                health_status['response_times']['write_db'] = response_time
        except Exception as e:
            logger.error("Write database health check failed", error=str(e))
            health_status['write_db'] = False
        
        # Check read databases
        for i, engine in enumerate(self.read_engines):
            try:
                start_time = time.time()
                with sessionmaker(bind=engine)() as db:
                    db.execute(text("SELECT 1"))
                    response_time = (time.time() - start_time) * 1000
                    health_status['read_dbs'].append(True)
                    health_status['response_times'][f'read_db_{i}'] = response_time
            except Exception as e:
                logger.error(f"Read database {i} health check failed", error=str(e))
                health_status['read_dbs'].append(False)
        
        # Get connection statistics
        health_status['connection_stats'] = self.get_connection_stats()
        
        # Determine overall health
        health_status['overall'] = health_status['write_db'] and any(health_status['read_dbs'])
        
        # Update last health check time
        self._connection_stats['last_health_check'] = time.time()
        
        return health_status

db_manager = DatabaseManager()

# Dependency functions
def get_db() -> Generator:
    """Database dependency for write operations. Rollback on failure, always close (no connection leaks)."""
    db = db_manager.get_write_session()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def get_read_db() -> Generator:
    """Database dependency for read operations. Rollback on failure, always close."""
    db = db_manager.get_read_session()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

@asynccontextmanager
async def get_async_read_db():
    """Async database dependency for read operations"""
    db = await db_manager.get_read_session_async()
    try:
        yield db
    finally:
        db.close()

def get_redis():
    """Redis dependency"""
    return redis_manager.get_client()

# Indexes and pgvector: Performance indexes are in Alembic migrations (e.g. 008_add_performance_indexes).
# If using Postgres with pgvector, add: CREATE EXTENSION IF NOT EXISTS vector; in a migration.

# Database initialization (lightweight: connection check only; indexes via Alembic migrations)
async def initialize_database():
    """Lightweight startup: verify DB connectivity only. Do not run migrations or create indexes."""
    try:
        with db_manager.get_write_session() as db:
            db.execute(text("SELECT 1"))
        logger.info("Database connection verified")
    except Exception as e:
        logger.error("Database connection check failed", error=str(e))
        raise
