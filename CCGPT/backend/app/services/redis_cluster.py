"""
Redis Clustering Service
Distributed caching with load balancing and failover
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional, Union, Tuple
from dataclasses import dataclass
from enum import Enum
import json
import time
import hashlib
from datetime import datetime, timedelta
import structlog

import redis
import redis.asyncio as aioredis
from redis.asyncio import Redis
from redis.asyncio.connection import ConnectionPool
from redis.exceptions import RedisError, ConnectionError, TimeoutError

from app.core.config import settings
from app.core.database import get_redis

logger = structlog.get_logger()


class RedisNodeStatus(Enum):
    """Redis cluster node status"""
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    MAINTENANCE = "maintenance"
    UNKNOWN = "unknown"


@dataclass
class RedisNode:
    """Redis cluster node definition"""
    node_id: str
    host: str
    port: int
    role: str  # master, replica
    status: RedisNodeStatus
    last_health_check: datetime
    response_time: float
    memory_usage: int
    connected_clients: int
    keyspace_hits: int
    keyspace_misses: int
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'node_id': self.node_id,
            'host': self.host,
            'port': self.port,
            'role': self.role,
            'status': self.status.value,
            'last_health_check': self.last_health_check.isoformat(),
            'response_time': self.response_time,
            'memory_usage': self.memory_usage,
            'connected_clients': self.connected_clients,
            'keyspace_hits': self.keyspace_hits,
            'keyspace_misses': self.keyspace_misses
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'RedisNode':
        return cls(
            node_id=data['node_id'],
            host=data['host'],
            port=data['port'],
            role=data['role'],
            status=RedisNodeStatus(data['status']),
            last_health_check=datetime.fromisoformat(data['last_health_check']),
            response_time=data['response_time'],
            memory_usage=data['memory_usage'],
            connected_clients=data['connected_clients'],
            keyspace_hits=data['keyspace_hits'],
            keyspace_misses=data['keyspace_misses']
        )


class RedisCluster:
    """Redis cluster manager with load balancing and failover"""
    
    def __init__(self, nodes: List[Dict[str, Any]] = None):
        self.nodes: Dict[str, RedisNode] = {}
        self.clients: Dict[str, Redis] = {}
        self.connection_pools: Dict[str, ConnectionPool] = {}
        
        # Cluster configuration
        self.cluster_key = "redis:cluster"
        self.health_check_interval = 30  # seconds
        self.health_check_timeout = 5  # seconds
        self.max_retries = 3
        self.retry_delay = 1  # seconds
        
        # Load balancing strategy
        self.load_balancing_strategy = "round_robin"  # round_robin, least_connections, consistent_hash
        self.current_node_index = 0
        
        # Initialize nodes
        if nodes:
            self._initialize_nodes(nodes)
        else:
            self._load_nodes_from_config()
        
        # Start health monitoring
        self._health_monitor_task = None
        self._start_health_monitoring()
    
    def _initialize_nodes(self, nodes: List[Dict[str, Any]]):
        """Initialize cluster nodes"""
        for node_config in nodes:
            node = RedisNode(
                node_id=node_config['node_id'],
                host=node_config['host'],
                port=node_config['port'],
                role=node_config.get('role', 'master'),
                status=RedisNodeStatus.UNKNOWN,
                last_health_check=datetime.utcnow(),
                response_time=0.0,
                memory_usage=0,
                connected_clients=0,
                keyspace_hits=0,
                keyspace_misses=0
            )
            self.nodes[node.node_id] = node
            self._create_connection_pool(node)
    
    def _load_nodes_from_config(self):
        """Load nodes from configuration"""
        # Default nodes from docker-compose
        default_nodes = [
            {'node_id': 'redis-master', 'host': 'redis-master', 'port': 6379, 'role': 'master'},
            {'node_id': 'redis-replica-1', 'host': 'redis-replica-1', 'port': 6379, 'role': 'replica'},
            {'node_id': 'redis-replica-2', 'host': 'redis-replica-2', 'port': 6379, 'role': 'replica'}
        ]
        
        # Load from environment or use defaults
        redis_nodes = getattr(settings, 'REDIS_NODES', default_nodes)
        self._initialize_nodes(redis_nodes)
    
    def _create_connection_pool(self, node: RedisNode) -> ConnectionPool:
        """Create Redis connection pool for node"""
        try:
            pool = ConnectionPool(
                host=node.host,
                port=node.port,
                max_connections=50,
                retry_on_timeout=True,
                socket_keepalive=True,
                socket_keepalive_options={
                    1: 1,  # TCP_KEEPIDLE
                    2: 3,  # TCP_KEEPINTVL
                    3: 5,  # TCP_KEEPCNT
                },
                socket_timeout=1.0,
                socket_connect_timeout=1.0,
                decode_responses=True
            )
            
            self.connection_pools[node.node_id] = pool
            self.clients[node.node_id] = Redis(connection_pool=pool)
            
            logger.info(f"Created connection pool for Redis node {node.node_id}")
            return pool
            
        except Exception as e:
            logger.error(f"Failed to create connection pool for {node.node_id}: {str(e)}")
            return None
    
    def _start_health_monitoring(self):
        """Start health monitoring task"""
        if self._health_monitor_task is None or self._health_monitor_task.done():
            try:
                # Only create task if there's a running event loop
                loop = asyncio.get_running_loop()
                self._health_monitor_task = asyncio.create_task(self._health_monitor_loop())
            except RuntimeError:
                # No running event loop, skip health monitoring for now
                # It will be started when the service is properly initialized
                pass
    
    async def _health_monitor_loop(self):
        """Health monitoring loop"""
        while True:
            try:
                await self._check_all_nodes_health()
                await asyncio.sleep(self.health_check_interval)
            except Exception as e:
                logger.error(f"Health monitoring error: {str(e)}")
                await asyncio.sleep(5)
    
    async def _check_all_nodes_health(self):
        """Check health of all nodes"""
        for node_id, node in self.nodes.items():
            await self._check_node_health(node)
    
    async def _check_node_health(self, node: RedisNode):
        """Check health of a single node"""
        try:
            start_time = time.time()
            
            client = self.clients.get(node.node_id)
            if client:
                # Test connection with ping
                await client.ping()
                response_time = (time.time() - start_time) * 1000
                
                # Get server info
                info = await client.info()
                
                # Update node status
                node.status = RedisNodeStatus.HEALTHY
                node.last_health_check = datetime.utcnow()
                node.response_time = response_time
                node.memory_usage = int(info.get('used_memory', 0))
                node.connected_clients = int(info.get('connected_clients', 0))
                node.keyspace_hits = int(info.get('keyspace_hits', 0))
                node.keyspace_misses = int(info.get('keyspace_misses', 0))
                
                logger.debug(f"Node {node.node_id} is healthy (response time: {response_time:.2f}ms)")
            else:
                # Try to reconnect
                self._create_connection_pool(node)
                if node.node_id in self.clients:
                    node.status = RedisNodeStatus.HEALTHY
                else:
                    node.status = RedisNodeStatus.UNHEALTHY
                    
        except Exception as e:
            logger.warning(f"Node {node.node_id} health check failed: {str(e)}")
            node.status = RedisNodeStatus.UNHEALTHY
            node.last_health_check = datetime.utcnow()
    
    def get_healthy_nodes(self) -> List[RedisNode]:
        """Get list of healthy nodes"""
        return [node for node in self.nodes.values() if node.status == RedisNodeStatus.HEALTHY]
    
    def get_master_nodes(self) -> List[RedisNode]:
        """Get master nodes"""
        return [node for node in self.get_healthy_nodes() if node.role == 'master']
    
    def get_replica_nodes(self) -> List[RedisNode]:
        """Get replica nodes"""
        return [node for node in self.get_healthy_nodes() if node.role == 'replica']
    
    def select_node(self, operation: str = "read", key: str = None) -> Optional[RedisNode]:
        """Select a node for operation using load balancing strategy"""
        if operation == "write":
            # For writes, prefer master nodes
            available_nodes = self.get_master_nodes()
        else:
            # For reads, prefer replica nodes, fallback to master
            available_nodes = self.get_replica_nodes()
            if not available_nodes:
                available_nodes = self.get_master_nodes()
        
        if not available_nodes:
            logger.error("No healthy Redis nodes available")
            return None
        
        if len(available_nodes) == 1:
            return available_nodes[0]
        
        if self.load_balancing_strategy == "round_robin":
            return self._round_robin_selection(available_nodes)
        elif self.load_balancing_strategy == "least_connections":
            return self._least_connections_selection(available_nodes)
        elif self.load_balancing_strategy == "consistent_hash":
            return self._consistent_hash_selection(available_nodes, key)
        else:
            return available_nodes[0]
    
    def _round_robin_selection(self, nodes: List[RedisNode]) -> RedisNode:
        """Round-robin node selection"""
        node = nodes[self.current_node_index % len(nodes)]
        self.current_node_index = (self.current_node_index + 1) % len(nodes)
        return node
    
    def _least_connections_selection(self, nodes: List[RedisNode]) -> RedisNode:
        """Select node with least connections"""
        return min(nodes, key=lambda n: n.connected_clients)
    
    def _consistent_hash_selection(self, nodes: List[RedisNode], key: str = None) -> RedisNode:
        """Consistent hash node selection"""
        if not key:
            key = "default"
        
        # Simple consistent hashing
        hash_value = int(hashlib.md5(key.encode()).hexdigest(), 16)
        node_index = hash_value % len(nodes)
        return nodes[node_index]
    
    async def execute_with_retry(self, operation: callable, *args, **kwargs) -> Any:
        """Execute operation with retry logic"""
        last_error = None
        
        for attempt in range(self.max_retries):
            try:
                # Determine operation type
                op_type = "read" if operation.__name__ in ['get', 'hget', 'hgetall', 'keys', 'exists'] else "write"
                key = args[0] if args else None
                
                node = self.select_node(op_type, key)
                if not node:
                    raise Exception("No healthy nodes available")
                
                client = self.clients.get(node.node_id)
                if not client:
                    raise Exception(f"No client available for node {node.node_id}")
                
                # Execute operation
                result = await operation(client, *args, **kwargs)
                return result
                
            except Exception as e:
                last_error = e
                logger.warning(f"Operation attempt {attempt + 1} failed: {str(e)}")
                
                # Mark node as unhealthy if it's consistently failing
                if attempt == self.max_retries - 1 and node:
                    node.status = RedisNodeStatus.UNHEALTHY
                
                # Wait before retry
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay * (2 ** attempt))
        
        raise Exception(f"Operation failed after {self.max_retries} attempts: {str(last_error)}")
    
    # Redis operations with cluster support
    async def get(self, key: str) -> Optional[str]:
        """Get value by key"""
        async def _get(client, key):
            return await client.get(key)
        
        return await self.execute_with_retry(_get, key)
    
    async def set(self, key: str, value: str, ex: int = None) -> bool:
        """Set key-value pair"""
        async def _set(client, key, value, ex):
            return await client.set(key, value, ex=ex)
        
        return await self.execute_with_retry(_set, key, value, ex)
    
    async def delete(self, key: str) -> int:
        """Delete key"""
        async def _delete(client, key):
            return await client.delete(key)
        
        return await self.execute_with_retry(_delete, key)
    
    async def exists(self, key: str) -> bool:
        """Check if key exists"""
        async def _exists(client, key):
            return await client.exists(key)
        
        return await self.execute_with_retry(_exists, key)
    
    async def expire(self, key: str, time: int) -> bool:
        """Set key expiration"""
        async def _expire(client, key, time):
            return await client.expire(key, time)
        
        return await self.execute_with_retry(_expire, key, time)
    
    async def hget(self, name: str, key: str) -> Optional[str]:
        """Get hash field value"""
        async def _hget(client, name, key):
            return await client.hget(name, key)
        
        return await self.execute_with_retry(_hget, name, key)
    
    async def hset(self, name: str, key: str = None, value: str = None, mapping: Dict[str, str] = None) -> int:
        """Set hash field value"""
        async def _hset(client, name, key, value, mapping):
            return await client.hset(name, key, value, mapping)
        
        return await self.execute_with_retry(_hset, name, key, value, mapping)
    
    async def hgetall(self, name: str) -> Dict[str, str]:
        """Get all hash fields"""
        async def _hgetall(client, name):
            return await client.hgetall(name)
        
        return await self.execute_with_retry(_hgetall, name)
    
    async def hdel(self, name: str, key: str) -> int:
        """Delete hash field"""
        async def _hdel(client, name, key):
            return await client.hdel(name, key)
        
        return await self.execute_with_retry(_hdel, name, key)
    
    async def lpush(self, name: str, value: str) -> int:
        """Push to list (left)"""
        async def _lpush(client, name, value):
            return await client.lpush(name, value)
        
        return await self.execute_with_retry(_lpush, name, value)
    
    async def rpop(self, name: str) -> Optional[str]:
        """Pop from list (right)"""
        async def _rpop(client, name):
            return await client.rpop(name)
        
        return await self.execute_with_retry(_rpop, name)
    
    async def llen(self, name: str) -> int:
        """Get list length"""
        async def _llen(client, name):
            return await client.llen(name)
        
        return await self.execute_with_retry(_llen, name)
    
    async def sadd(self, name: str, value: str) -> int:
        """Add to set"""
        async def _sadd(client, name, value):
            return await client.sadd(name, value)
        
        return await self.execute_with_retry(_sadd, name, value)
    
    async def smembers(self, name: str) -> set:
        """Get set members"""
        async def _smembers(client, name):
            return await client.smembers(name)
        
        return await self.execute_with_retry(_smembers, name)
    
    async def zadd(self, name: str, mapping: Dict[str, float]) -> int:
        """Add to sorted set"""
        async def _zadd(client, name, mapping):
            return await client.zadd(name, mapping)
        
        return await self.execute_with_retry(_zadd, name, mapping)
    
    async def zrange(self, name: str, start: int, end: int, withscores: bool = False) -> List:
        """Get sorted set range"""
        async def _zrange(client, name, start, end, withscores):
            return await client.zrange(name, start, end, withscores=withscores)
        
        return await self.execute_with_retry(_zrange, name, start, end, withscores)
    
    async def pipeline(self):
        """Get pipeline for batch operations"""
        # For simplicity, return a single node pipeline
        # In a real implementation, you'd need to handle pipeline distribution
        node = self.select_node("write")
        if not node:
            raise Exception("No healthy nodes available")
        
        client = self.clients.get(node.node_id)
        if not client:
            raise Exception(f"No client available for node {node.node_id}")
        
        return client.pipeline()
    
    async def get_cluster_stats(self) -> Dict[str, Any]:
        """Get cluster statistics"""
        healthy_nodes = self.get_healthy_nodes()
        master_nodes = self.get_master_nodes()
        replica_nodes = self.get_replica_nodes()
        
        total_memory = sum(node.memory_usage for node in healthy_nodes)
        total_clients = sum(node.connected_clients for node in healthy_nodes)
        total_hits = sum(node.keyspace_hits for node in healthy_nodes)
        total_misses = sum(node.keyspace_misses for node in healthy_nodes)
        
        hit_rate = total_hits / (total_hits + total_misses) if (total_hits + total_misses) > 0 else 0
        
        stats = {
            'total_nodes': len(self.nodes),
            'healthy_nodes': len(healthy_nodes),
            'unhealthy_nodes': len(self.nodes) - len(healthy_nodes),
            'master_nodes': len(master_nodes),
            'replica_nodes': len(replica_nodes),
            'total_memory_usage': total_memory,
            'total_connected_clients': total_clients,
            'hit_rate': hit_rate,
            'nodes': {node_id: node.to_dict() for node_id, node in self.nodes.items()},
            'load_balancing_strategy': self.load_balancing_strategy,
            'last_health_check': datetime.utcnow().isoformat()
        }
        
        return stats
    
    async def shutdown(self):
        """Shutdown cluster manager"""
        if self._health_monitor_task:
            self._health_monitor_task.cancel()
            try:
                await self._health_monitor_task
            except asyncio.CancelledError:
                pass
        
        # Close all clients
        for client in self.clients.values():
            try:
                await client.close()
            except:
                pass


# Global cluster instance (lazy initialization)
redis_cluster = None

def get_redis_cluster_instance():
    """Get or create Redis cluster instance"""
    global redis_cluster
    if redis_cluster is None:
        redis_cluster = RedisCluster()
    return redis_cluster


async def get_redis_cluster() -> RedisCluster:
    """Get Redis cluster instance"""
    return get_redis_cluster_instance()
