"""
Async File Processing Pipeline with Worker Queues
Enterprise-grade file processing with horizontal scaling support
"""

import asyncio
import logging
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass
from enum import Enum
from datetime import datetime, timedelta
import uuid
import json
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
import multiprocessing as mp
from pathlib import Path
import aiofiles
import structlog

from app.core.config import settings
from app.core.database import get_redis
from app.services.production_rag_system import ProductionFileProcessor
from app.models import Document, Workspace

logger = structlog.get_logger()


class ProcessingPriority(Enum):
    """File processing priority levels"""
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class ProcessingStatus(Enum):
    """File processing status"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class ProcessingJob:
    """File processing job definition"""
    job_id: str
    file_path: str
    workspace_id: str
    user_id: str
    priority: ProcessingPriority
    status: ProcessingStatus
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    progress: float = 0.0
    metadata: Dict[str, Any] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for Redis storage"""
        return {
            'job_id': self.job_id,
            'file_path': self.file_path,
            'workspace_id': self.workspace_id,
            'user_id': self.user_id,
            'priority': self.priority.value,
            'status': self.status.value,
            'created_at': self.created_at.isoformat(),
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'error_message': self.error_message,
            'progress': self.progress,
            'metadata': self.metadata or {}
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ProcessingJob':
        """Create from dictionary"""
        return cls(
            job_id=data['job_id'],
            file_path=data['file_path'],
            workspace_id=data['workspace_id'],
            user_id=data['user_id'],
            priority=ProcessingPriority(data['priority']),
            status=ProcessingStatus(data['status']),
            created_at=datetime.fromisoformat(data['created_at']),
            started_at=datetime.fromisoformat(data['started_at']) if data['started_at'] else None,
            completed_at=datetime.fromisoformat(data['completed_at']) if data['completed_at'] else None,
            error_message=data.get('error_message'),
            progress=data.get('progress', 0.0),
            metadata=data.get('metadata', {})
        )


class AsyncFileProcessor:
    """Async file processing with worker queues and horizontal scaling"""
    
    def __init__(self, max_workers: int = None, use_processes: bool = True):
        self.max_workers = max_workers or min(mp.cpu_count(), 8)
        self.use_processes = use_processes
        self.redis = get_redis()
        
        # Worker pools
        if use_processes:
            self.process_pool = ProcessPoolExecutor(max_workers=self.max_workers)
        else:
            self.thread_pool = ThreadPoolExecutor(max_workers=self.max_workers)
        
        # Queue names
        self.pending_queue = "file_processing:pending"
        self.processing_queue = "file_processing:processing"
        self.completed_queue = "file_processing:completed"
        self.failed_queue = "file_processing:failed"
        
        # Job storage
        self.job_storage = "file_processing:jobs"
        
        # Worker management
        self.workers: List[asyncio.Task] = []
        self.is_running = False
        
        # Statistics
        self.stats = {
            'total_processed': 0,
            'total_failed': 0,
            'total_cancelled': 0,
            'active_workers': 0,
            'queue_sizes': {
                'pending': 0,
                'processing': 0,
                'completed': 0,
                'failed': 0
            }
        }
    
    async def start_workers(self, num_workers: int = None):
        """Start worker processes"""
        if self.is_running:
            logger.warning("Workers already running")
            return
        
        num_workers = num_workers or self.max_workers
        self.is_running = True
        
        # Start worker tasks
        for i in range(num_workers):
            worker_task = asyncio.create_task(self._worker_loop(f"worker-{i}"))
            self.workers.append(worker_task)
        
        logger.info(f"Started {num_workers} file processing workers")
    
    async def stop_workers(self):
        """Stop all worker processes"""
        if not self.is_running:
            return
        
        self.is_running = False
        
        # Cancel all worker tasks
        for worker in self.workers:
            worker.cancel()
        
        # Wait for workers to finish
        await asyncio.gather(*self.workers, return_exceptions=True)
        self.workers.clear()
        
        logger.info("Stopped all file processing workers")
    
    async def enqueue_file(
        self,
        file_path: str,
        workspace_id: str,
        user_id: str,
        priority: ProcessingPriority = ProcessingPriority.NORMAL,
        metadata: Dict[str, Any] = None
    ) -> str:
        """Enqueue a file for processing"""
        job_id = str(uuid.uuid4())
        
        job = ProcessingJob(
            job_id=job_id,
            file_path=file_path,
            workspace_id=workspace_id,
            user_id=user_id,
            priority=priority,
            status=ProcessingStatus.PENDING,
            created_at=datetime.utcnow(),
            metadata=metadata or {}
        )
        
        # Store job data
        await self._store_job(job)
        
        # Add to appropriate queue based on priority
        queue_name = self._get_priority_queue(priority)
        await self.redis.lpush(queue_name, job_id)
        
        # Update statistics
        await self._update_queue_stats()
        
        logger.info(f"Enqueued file processing job {job_id} with priority {priority.value}")
        return job_id
    
    async def get_job_status(self, job_id: str) -> Optional[ProcessingJob]:
        """Get job status"""
        job_data = await self.redis.hget(self.job_storage, job_id)
        if not job_data:
            return None
        
        return ProcessingJob.from_dict(json.loads(job_data))
    
    async def cancel_job(self, job_id: str) -> bool:
        """Cancel a pending job"""
        job = await self.get_job_status(job_id)
        if not job or job.status != ProcessingStatus.PENDING:
            return False
        
        # Update job status
        job.status = ProcessingStatus.CANCELLED
        job.completed_at = datetime.utcnow()
        await self._store_job(job)
        
        # Remove from pending queue
        await self.redis.lrem(self.pending_queue, 1, job_id)
        
        # Update statistics
        await self._update_queue_stats()
        
        logger.info(f"Cancelled job {job_id}")
        return True
    
    async def get_queue_stats(self) -> Dict[str, Any]:
        """Get queue statistics"""
        await self._update_queue_stats()
        return self.stats.copy()
    
    async def _worker_loop(self, worker_name: str):
        """Main worker loop"""
        logger.info(f"Worker {worker_name} started")
        
        while self.is_running:
            try:
                # Get next job from any priority queue
                job_id = await self._get_next_job()
                if not job_id:
                    await asyncio.sleep(1)  # No jobs available
                    continue
                
                # Process the job
                await self._process_job(job_id, worker_name)
                
            except asyncio.CancelledError:
                logger.info(f"Worker {worker_name} cancelled")
                break
            except Exception as e:
                logger.error(f"Worker {worker_name} error: {str(e)}")
                await asyncio.sleep(5)  # Wait before retrying
        
        logger.info(f"Worker {worker_name} stopped")
    
    async def _get_next_job(self) -> Optional[str]:
        """Get next job from priority queues"""
        # Check queues in priority order
        priority_queues = [
            f"{self.pending_queue}:urgent",
            f"{self.pending_queue}:high",
            f"{self.pending_queue}:normal",
            f"{self.pending_queue}:low"
        ]
        
        for queue in priority_queues:
            job_id = await self.redis.rpop(queue)
            if job_id:
                return job_id.decode() if isinstance(job_id, bytes) else job_id
        
        return None
    
    async def _process_job(self, job_id: str, worker_name: str):
        """Process a single job"""
        job = await self.get_job_status(job_id)
        if not job:
            logger.error(f"Job {job_id} not found")
            return
        
        # Update job status
        job.status = ProcessingStatus.PROCESSING
        job.started_at = datetime.utcnow()
        await self._store_job(job)
        
        # Move to processing queue
        await self.redis.lpush(self.processing_queue, job_id)
        
        try:
            logger.info(f"Worker {worker_name} processing job {job_id}")
            
            # Process file based on type
            result = await self._process_file_async(job)
            
            # Update job status
            job.status = ProcessingStatus.COMPLETED
            job.completed_at = datetime.utcnow()
            job.progress = 100.0
            job.metadata.update(result)
            await self._store_job(job)
            
            # Move to completed queue
            await self.redis.lpush(self.completed_queue, job_id)
            await self.redis.lrem(self.processing_queue, 1, job_id)
            
            # Update statistics
            self.stats['total_processed'] += 1
            await self._update_queue_stats()
            
            logger.info(f"Worker {worker_name} completed job {job_id}")
            
        except Exception as e:
            logger.error(f"Worker {worker_name} failed job {job_id}: {str(e)}")
            
            # Update job status
            job.status = ProcessingStatus.FAILED
            job.completed_at = datetime.utcnow()
            job.error_message = str(e)
            await self._store_job(job)
            
            # Move to failed queue
            await self.redis.lpush(self.failed_queue, job_id)
            await self.redis.lrem(self.processing_queue, 1, job_id)
            
            # Update statistics
            self.stats['total_failed'] += 1
            await self._update_queue_stats()
    
    async def _process_file_async(self, job: ProcessingJob) -> Dict[str, Any]:
        """Process file asynchronously"""
        file_path = Path(job.file_path)
        
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        
        # Update progress
        job.progress = 10.0
        await self._store_job(job)
        
        # Process file based on type
        processor = ProductionFileProcessor()
        
        if self.use_processes:
            # Use process pool for CPU-intensive tasks
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                self.process_pool,
                self._process_file_sync,
                str(file_path),
                job.workspace_id,
                job.metadata
            )
        else:
            # Use thread pool for I/O-intensive tasks
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                self.thread_pool,
                self._process_file_sync,
                str(file_path),
                job.workspace_id,
                job.metadata
            )
        
        # Update progress
        job.progress = 90.0
        await self._store_job(job)
        
        return result
    
    def _process_file_sync(self, file_path: str, workspace_id: str, metadata: Dict[str, Any]) -> Dict[str, Any]:
        """Synchronous file processing (runs in worker process/thread)"""
        try:
            processor = ProductionFileProcessor()
            
            # Process file
            result = processor.process_file(
                file_path=file_path,
                workspace_id=workspace_id,
                chunking_strategy="semantic",
                retrieval_strategy="hybrid"
            )
            
            return {
                'chunks_created': len(result.get('chunks', [])),
                'processing_time': result.get('processing_time', 0),
                'file_size': result.get('file_size', 0),
                'file_type': result.get('file_type', 'unknown'),
                'language': result.get('language', 'unknown'),
                'keywords': result.get('keywords', []),
                'status': 'success'
            }
            
        except Exception as e:
            logger.error(f"File processing error: {str(e)}")
            raise
    
    def _get_priority_queue(self, priority: ProcessingPriority) -> str:
        """Get queue name for priority"""
        return f"{self.pending_queue}:{priority.value}"
    
    async def _store_job(self, job: ProcessingJob):
        """Store job data in Redis"""
        await self.redis.hset(
            self.job_storage,
            job.job_id,
            json.dumps(job.to_dict())
        )
    
    async def _update_queue_stats(self):
        """Update queue statistics"""
        self.stats['queue_sizes'] = {
            'pending': await self.redis.llen(self.pending_queue),
            'processing': await self.redis.llen(self.processing_queue),
            'completed': await self.redis.llen(self.completed_queue),
            'failed': await self.redis.llen(self.failed_queue)
        }
        self.stats['active_workers'] = len(self.workers)
    
    async def cleanup_old_jobs(self, max_age_hours: int = 24):
        """Clean up old completed/failed jobs"""
        cutoff_time = datetime.utcnow() - timedelta(hours=max_age_hours)
        
        # Get all job IDs
        job_ids = await self.redis.hkeys(self.job_storage)
        
        for job_id in job_ids:
            job_data = await self.redis.hget(self.job_storage, job_id)
            if not job_data:
                continue
            
            job = ProcessingJob.from_dict(json.loads(job_data))
            
            # Remove old completed/failed jobs
            if (job.status in [ProcessingStatus.COMPLETED, ProcessingStatus.FAILED] and
                job.completed_at and job.completed_at < cutoff_time):
                
                await self.redis.hdel(self.job_storage, job_id)
                logger.info(f"Cleaned up old job {job_id}")


# Global processor instance
file_processor = AsyncFileProcessor()


async def get_file_processor() -> AsyncFileProcessor:
    """Get file processor instance"""
    return file_processor


# API endpoints for file processing
async def enqueue_file_processing(
    file_path: str,
    workspace_id: str,
    user_id: str,
    priority: ProcessingPriority = ProcessingPriority.NORMAL,
    metadata: Dict[str, Any] = None
) -> str:
    """Enqueue file for processing"""
    processor = await get_file_processor()
    return await processor.enqueue_file(
        file_path=file_path,
        workspace_id=workspace_id,
        user_id=user_id,
        priority=priority,
        metadata=metadata
    )


async def get_processing_status(job_id: str) -> Optional[ProcessingJob]:
    """Get processing status"""
    processor = await get_file_processor()
    return await processor.get_job_status(job_id)


async def cancel_processing(job_id: str) -> bool:
    """Cancel processing job"""
    processor = await get_file_processor()
    return await processor.cancel_job(job_id)
