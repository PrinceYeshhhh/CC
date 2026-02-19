"""
ChromaDB Clustering Service
Distributed vector database with load balancing and failover
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional, Union
from dataclasses import dataclass
from enum import Enum
import json
import time
import hashlib
from datetime import datetime, timedelta
import structlog

import chromadb
from chromadb.config import Settings
from chromadb.api.models.Collection import Collection
from chromadb.errors import ChromaError, InvalidDimensionException

from app.core.config import settings
from app.core.database import get_redis

logger = structlog.get_logger()


class ClusterNodeStatus(Enum):
    """ChromaDB cluster node status"""
    HEALTHY = "healthy"
    UNHEALTHY = "unhealthy"
    MAINTENANCE = "maintenance"
    UNKNOWN = "unknown"


@dataclass
class ClusterNode:
    """ChromaDB cluster node definition"""
    node_id: str
    host: str
    port: int
    status: ClusterNodeStatus
    last_health_check: datetime
    response_time: float
    collections: List[str]
    load_factor: float = 1.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'node_id': self.node_id,
            'host': self.host,
            'port': self.port,
            'status': self.status.value,
            'last_health_check': self.last_health_check.isoformat(),
            'response_time': self.response_time,
            'collections': self.collections,
            'load_factor': self.load_factor
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ClusterNode':
        return cls(
            node_id=data['node_id'],
            host=data['host'],
            port=data['port'],
            status=ClusterNodeStatus(data['status']),
            last_health_check=datetime.fromisoformat(data['last_health_check']),
            response_time=data['response_time'],
            collections=data['collections'],
            load_factor=data.get('load_factor', 1.0)
        )


class ChromaDBCluster:
    """ChromaDB cluster manager with load balancing and failover"""
    
    def __init__(self, nodes: List[Dict[str, Any]] = None):
        self.redis = get_redis()
        self.nodes: Dict[str, ClusterNode] = {}
        self.current_node_index = 0
        self.clients: Dict[str, chromadb.ClientAPI] = {}
        
        # Cluster configuration
        self.cluster_key = "chromadb:cluster"
        self.health_check_interval = 30  # seconds
        self.health_check_timeout = 5  # seconds
        self.max_retries = 3
        self.retry_delay = 1  # seconds
        
        # Load balancing strategy
        self.load_balancing_strategy = "round_robin"  # round_robin, least_connections, consistent_hash
        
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
            node = ClusterNode(
                node_id=node_config['node_id'],
                host=node_config['host'],
                port=node_config['port'],
                status=ClusterNodeStatus.UNKNOWN,
                last_health_check=datetime.utcnow(),
                response_time=0.0,
                collections=[]
            )
            self.nodes[node.node_id] = node
            self._create_client(node)
    
    def _load_nodes_from_config(self):
        """Load nodes from configuration"""
        # Default nodes from docker-compose
        default_nodes = [
            {'node_id': 'chromadb-1', 'host': 'chromadb-1', 'port': 8000},
            {'node_id': 'chromadb-2', 'host': 'chromadb-2', 'port': 8000}
        ]
        
        # Load from environment or use defaults
        chromadb_nodes = getattr(settings, 'CHROMADB_NODES', default_nodes)
        self._initialize_nodes(chromadb_nodes)
    
    def _create_client(self, node: ClusterNode) -> chromadb.ClientAPI:
        """Create ChromaDB client for node"""
        try:
            client = chromadb.HttpClient(
                host=node.host,
                port=node.port,
                settings=Settings(
                    chroma_api_impl="chromadb.api.fastapi.FastAPI",
                    chroma_server_host=node.host,
                    chroma_server_http_port=node.port,
                    chroma_server_ssl_enabled=False,
                    anonymized_telemetry=False
                )
            )
            
            # Test connection
            client.heartbeat()
            self.clients[node.node_id] = client
            logger.info(f"Connected to ChromaDB node {node.node_id}")
            return client
            
        except Exception as e:
            logger.error(f"Failed to connect to ChromaDB node {node.node_id}: {str(e)}")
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
        
        # Store cluster state in Redis
        await self._store_cluster_state()
    
    async def _check_node_health(self, node: ClusterNode):
        """Check health of a single node"""
        try:
            start_time = time.time()
            
            # Test connection
            client = self.clients.get(node.node_id)
            if client:
                client.heartbeat()
                response_time = (time.time() - start_time) * 1000
                
                # Update node status
                node.status = ClusterNodeStatus.HEALTHY
                node.last_health_check = datetime.utcnow()
                node.response_time = response_time
                
                # Get collections
                try:
                    collections = client.list_collections()
                    node.collections = [col.name for col in collections]
                except Exception as e:
                    logger.warning(f"Failed to get collections from {node.node_id}: {str(e)}")
                    node.collections = []
                
                logger.debug(f"Node {node.node_id} is healthy (response time: {response_time:.2f}ms)")
            else:
                # Try to reconnect
                client = self._create_client(node)
                if client:
                    self.clients[node.node_id] = client
                    node.status = ClusterNodeStatus.HEALTHY
                else:
                    node.status = ClusterNodeStatus.UNHEALTHY
                    
        except Exception as e:
            logger.warning(f"Node {node.node_id} health check failed: {str(e)}")
            node.status = ClusterNodeStatus.UNHEALTHY
            node.last_health_check = datetime.utcnow()
    
    async def _store_cluster_state(self):
        """Store cluster state in Redis"""
        cluster_state = {
            'nodes': {node_id: node.to_dict() for node_id, node in self.nodes.items()},
            'last_updated': datetime.utcnow().isoformat(),
            'healthy_nodes': len([n for n in self.nodes.values() if n.status == ClusterNodeStatus.HEALTHY])
        }
        
        await self.redis.hset(
            self.cluster_key,
            mapping={'state': json.dumps(cluster_state)}
        )
    
    def get_healthy_nodes(self) -> List[ClusterNode]:
        """Get list of healthy nodes"""
        return [node for node in self.nodes.values() if node.status == ClusterNodeStatus.HEALTHY]
    
    def select_node(self, collection_name: str = None) -> Optional[ClusterNode]:
        """Select a node for operation using load balancing strategy"""
        healthy_nodes = self.get_healthy_nodes()
        
        if not healthy_nodes:
            logger.error("No healthy ChromaDB nodes available")
            return None
        
        if len(healthy_nodes) == 1:
            return healthy_nodes[0]
        
        if self.load_balancing_strategy == "round_robin":
            return self._round_robin_selection(healthy_nodes)
        elif self.load_balancing_strategy == "least_connections":
            return self._least_connections_selection(healthy_nodes)
        elif self.load_balancing_strategy == "consistent_hash":
            return self._consistent_hash_selection(healthy_nodes, collection_name)
        else:
            return healthy_nodes[0]
    
    def _round_robin_selection(self, nodes: List[ClusterNode]) -> ClusterNode:
        """Round-robin node selection"""
        node = nodes[self.current_node_index % len(nodes)]
        self.current_node_index = (self.current_node_index + 1) % len(nodes)
        return node
    
    def _least_connections_selection(self, nodes: List[ClusterNode]) -> ClusterNode:
        """Select node with least connections (based on load factor)"""
        return min(nodes, key=lambda n: n.load_factor)
    
    def _consistent_hash_selection(self, nodes: List[ClusterNode], key: str = None) -> ClusterNode:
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
                node = self.select_node()
                if not node:
                    raise Exception("No healthy nodes available")
                
                client = self.clients.get(node.node_id)
                if not client:
                    raise Exception(f"No client available for node {node.node_id}")
                
                # Execute operation
                result = await asyncio.get_event_loop().run_in_executor(
                    None, operation, client, *args, **kwargs
                )
                
                # Update load factor
                node.load_factor = min(node.load_factor + 0.1, 2.0)
                
                return result
                
            except Exception as e:
                last_error = e
                logger.warning(f"Operation attempt {attempt + 1} failed: {str(e)}")
                
                # Mark node as unhealthy if it's consistently failing
                if attempt == self.max_retries - 1:
                    if node:
                        node.status = ClusterNodeStatus.UNHEALTHY
                
                # Wait before retry
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay * (2 ** attempt))
        
        raise Exception(f"Operation failed after {self.max_retries} attempts: {str(last_error)}")
    
    async def create_collection(
        self,
        name: str,
        metadata: Dict[str, Any] = None,
        embedding_function=None
    ) -> Collection:
        """Create collection with load balancing"""
        def _create_collection(client, name, metadata, embedding_function):
            return client.create_collection(
                name=name,
                metadata=metadata,
                embedding_function=embedding_function
            )
        
        return await self.execute_with_retry(_create_collection, name, metadata, embedding_function)
    
    async def get_collection(self, name: str) -> Collection:
        """Get collection with load balancing"""
        def _get_collection(client, name):
            return client.get_collection(name)
        
        return await self.execute_with_retry(_get_collection, name)
    
    async def list_collections(self) -> List[Collection]:
        """List collections from healthy nodes"""
        def _list_collections(client):
            return client.list_collections()
        
        # Get collections from all healthy nodes and merge
        all_collections = {}
        
        for node in self.get_healthy_nodes():
            try:
                client = self.clients.get(node.node_id)
                if client:
                    collections = await asyncio.get_event_loop().run_in_executor(
                        None, _list_collections, client
                    )
                    for col in collections:
                        all_collections[col.name] = col
            except Exception as e:
                logger.warning(f"Failed to list collections from {node.node_id}: {str(e)}")
        
        return list(all_collections.values())
    
    async def add_documents(
        self,
        collection_name: str,
        documents: List[str],
        metadatas: List[Dict[str, Any]] = None,
        ids: List[str] = None,
        embeddings: List[List[float]] = None
    ) -> Dict[str, Any]:
        """Add documents to collection"""
        def _add_documents(client, collection_name, documents, metadatas, ids, embeddings):
            collection = client.get_collection(collection_name)
            return collection.add(
                documents=documents,
                metadatas=metadatas,
                ids=ids,
                embeddings=embeddings
            )
        
        return await self.execute_with_retry(
            _add_documents, collection_name, documents, metadatas, ids, embeddings
        )
    
    async def query_collection(
        self,
        collection_name: str,
        query_texts: List[str] = None,
        query_embeddings: List[List[float]] = None,
        n_results: int = 10,
        where: Dict[str, Any] = None,
        include: List[str] = None
    ) -> Dict[str, Any]:
        """Query collection with load balancing"""
        def _query_collection(client, collection_name, query_texts, query_embeddings, n_results, where, include):
            collection = client.get_collection(collection_name)
            return collection.query(
                query_texts=query_texts,
                query_embeddings=query_embeddings,
                n_results=n_results,
                where=where,
                include=include
            )
        
        return await self.execute_with_retry(
            _query_collection, collection_name, query_texts, query_embeddings, n_results, where, include
        )
    
    async def delete_collection(self, name: str) -> bool:
        """Delete collection from all nodes"""
        success_count = 0
        
        for node in self.get_healthy_nodes():
            try:
                client = self.clients.get(node.node_id)
                if client:
                    await asyncio.get_event_loop().run_in_executor(
                        None, client.delete_collection, name
                    )
                    success_count += 1
            except Exception as e:
                logger.warning(f"Failed to delete collection {name} from {node.node_id}: {str(e)}")
        
        return success_count > 0
    
    async def get_cluster_stats(self) -> Dict[str, Any]:
        """Get cluster statistics"""
        healthy_nodes = self.get_healthy_nodes()
        
        stats = {
            'total_nodes': len(self.nodes),
            'healthy_nodes': len(healthy_nodes),
            'unhealthy_nodes': len(self.nodes) - len(healthy_nodes),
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
                client.heartbeat()  # Test if client is still valid
            except:
                pass  # Client already closed or invalid


# Global cluster instance (lazy initialization)
chromadb_cluster = None

def get_chromadb_cluster_instance():
    """Get or create ChromaDB cluster instance"""
    global chromadb_cluster
    if chromadb_cluster is None:
        chromadb_cluster = ChromaDBCluster()
    return chromadb_cluster


async def get_chromadb_cluster() -> ChromaDBCluster:
    """Get ChromaDB cluster instance"""
    return get_chromadb_cluster_instance()
