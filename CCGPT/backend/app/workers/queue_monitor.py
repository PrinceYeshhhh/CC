"""
Queue Monitoring and Worker Scaling Service
Enterprise-grade worker management with auto-scaling
"""

import asyncio
import logging
from typing import Dict, List, Any, Optional, Callable
from dataclasses import dataclass
from enum import Enum
import json
import time
from datetime import datetime, timedelta
import structlog
import psutil
import os

from app.core.config import settings
from app.services.redis_cluster import get_redis_cluster
from app.services.async_file_processor import AsyncFileProcessor, ProcessingStatus

logger = structlog.get_logger()


class WorkerStatus(Enum):
    """Worker status"""
    IDLE = "idle"
    BUSY = "busy"
    ERROR = "error"
    STOPPED = "stopped"


class QueueType(Enum):
    """Queue types"""
    FILE_PROCESSING = "file_processing"
    EMAIL_SENDING = "email_sending"
    ANALYTICS = "analytics"
    CLEANUP = "cleanup"


@dataclass
class WorkerMetrics:
    """Worker performance metrics"""
    worker_id: str
    status: WorkerStatus
    cpu_usage: float
    memory_usage: float
    jobs_processed: int
    jobs_failed: int
    avg_processing_time: float
    last_activity: datetime
    error_count: int
    uptime: float
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'worker_id': self.worker_id,
            'status': self.status.value,
            'cpu_usage': self.cpu_usage,
            'memory_usage': self.memory_usage,
            'jobs_processed': self.jobs_processed,
            'jobs_failed': self.jobs_failed,
            'avg_processing_time': self.avg_processing_time,
            'last_activity': self.last_activity.isoformat(),
            'error_count': self.error_count,
            'uptime': self.uptime
        }


@dataclass
class QueueMetrics:
    """Queue performance metrics"""
    queue_name: str
    queue_type: QueueType
    pending_jobs: int
    processing_jobs: int
    completed_jobs: int
    failed_jobs: int
    avg_wait_time: float
    avg_processing_time: float
    throughput_per_minute: float
    error_rate: float
    last_updated: datetime
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'queue_name': self.queue_name,
            'queue_type': self.queue_type.value,
            'pending_jobs': self.pending_jobs,
            'processing_jobs': self.processing_jobs,
            'completed_jobs': self.completed_jobs,
            'failed_jobs': self.failed_jobs,
            'avg_wait_time': self.avg_wait_time,
            'avg_processing_time': self.avg_processing_time,
            'throughput_per_minute': self.throughput_per_minute,
            'error_rate': self.error_rate,
            'last_updated': self.last_updated.isoformat()
        }


class AutoScaler:
    """Auto-scaling configuration"""
    
    def __init__(self):
        self.min_workers = 2
        self.max_workers = 20
        self.scale_up_threshold = 0.8  # 80% CPU or queue length
        self.scale_down_threshold = 0.3  # 30% CPU or queue length
        self.scale_up_cooldown = 300  # 5 minutes
        self.scale_down_cooldown = 600  # 10 minutes
        self.last_scale_up = datetime.min
        self.last_scale_down = datetime.min


class QueueMonitor:
    """Queue monitoring and worker management service"""
    
    def __init__(self):
        self.redis_cluster = None
        self.workers: Dict[str, WorkerMetrics] = {}
        self.queues: Dict[str, QueueMetrics] = {}
        self.auto_scaler = AutoScaler()
        self.monitoring_interval = 30  # seconds
        self.is_monitoring = False
        self.monitor_task = None
        
        # Worker management
        self.worker_processes: Dict[str, asyncio.Task] = {}
        self.worker_start_time = {}
        
        # Performance thresholds
        self.cpu_threshold = 80.0  # 80% CPU usage
        self.memory_threshold = 85.0  # 85% memory usage
        self.queue_length_threshold = 100  # 100 pending jobs
        self.error_rate_threshold = 0.1  # 10% error rate
    
    async def start_monitoring(self):
        """Start queue monitoring"""
        if self.is_monitoring:
            logger.warning("Queue monitoring already started")
            return
        
        self.redis_cluster = await get_redis_cluster()
        self.is_monitoring = True
        
        # Start monitoring task
        self.monitor_task = asyncio.create_task(self._monitoring_loop())
        
        logger.info("Queue monitoring started")
    
    async def stop_monitoring(self):
        """Stop queue monitoring"""
        if not self.is_monitoring:
            return
        
        self.is_monitoring = False
        
        if self.monitor_task:
            self.monitor_task.cancel()
            try:
                await self.monitor_task
            except asyncio.CancelledError:
                pass
        
        # Stop all workers
        await self._stop_all_workers()
        
        logger.info("Queue monitoring stopped")
    
    async def _monitoring_loop(self):
        """Main monitoring loop"""
        while self.is_monitoring:
            try:
                # Collect metrics
                await self._collect_worker_metrics()
                await self._collect_queue_metrics()
                
                # Check auto-scaling
                await self._check_auto_scaling()
                
                # Store metrics
                await self._store_metrics()
                
                # Wait for next interval
                await asyncio.sleep(self.monitoring_interval)
                
            except Exception as e:
                logger.error(f"Monitoring loop error: {str(e)}")
                await asyncio.sleep(5)
    
    async def _collect_worker_metrics(self):
        """Collect worker performance metrics"""
        for worker_id, worker_task in self.worker_processes.items():
            try:
                # Get process info
                process = psutil.Process(os.getpid())
                cpu_usage = process.cpu_percent()
                memory_usage = process.memory_percent()
                
                # Calculate uptime
                start_time = self.worker_start_time.get(worker_id, datetime.utcnow())
                uptime = (datetime.utcnow() - start_time).total_seconds()
                
                # Determine status
                status = WorkerStatus.BUSY if worker_task and not worker_task.done() else WorkerStatus.IDLE
                
                # Update or create worker metrics
                if worker_id in self.workers:
                    worker = self.workers[worker_id]
                    worker.cpu_usage = cpu_usage
                    worker.memory_usage = memory_usage
                    worker.status = status
                    worker.uptime = uptime
                    worker.last_activity = datetime.utcnow()
                else:
                    self.workers[worker_id] = WorkerMetrics(
                        worker_id=worker_id,
                        status=status,
                        cpu_usage=cpu_usage,
                        memory_usage=memory_usage,
                        jobs_processed=0,
                        jobs_failed=0,
                        avg_processing_time=0.0,
                        last_activity=datetime.utcnow(),
                        error_count=0,
                        uptime=uptime
                    )
                
            except Exception as e:
                logger.error(f"Failed to collect metrics for worker {worker_id}: {str(e)}")
    
    async def _collect_queue_metrics(self):
        """Collect queue performance metrics"""
        if not self.redis_cluster:
            return
        
        try:
            # File processing queue metrics
            pending = await self.redis_cluster.llen("file_processing:pending")
            processing = await self.redis_cluster.llen("file_processing:processing")
            completed = await self.redis_cluster.llen("file_processing:completed")
            failed = await self.redis_cluster.llen("file_processing:failed")
            
            # Calculate error rate
            total_jobs = completed + failed
            error_rate = failed / total_jobs if total_jobs > 0 else 0.0
            
            # Calculate throughput (simplified)
            throughput_per_minute = completed / max(1, len(self.workers)) if self.workers else 0
            
            self.queues["file_processing"] = QueueMetrics(
                queue_name="file_processing",
                queue_type=QueueType.FILE_PROCESSING,
                pending_jobs=pending,
                processing_jobs=processing,
                completed_jobs=completed,
                failed_jobs=failed,
                avg_wait_time=0.0,  # Would need more complex tracking
                avg_processing_time=0.0,  # Would need more complex tracking
                throughput_per_minute=throughput_per_minute,
                error_rate=error_rate,
                last_updated=datetime.utcnow()
            )
            
        except Exception as e:
            logger.error(f"Failed to collect queue metrics: {str(e)}")
    
    async def _check_auto_scaling(self):
        """Check if auto-scaling is needed"""
        if not self.workers or not self.queues:
            return
        
        current_time = datetime.utcnow()
        
        # Calculate average CPU usage
        avg_cpu = sum(w.cpu_usage for w in self.workers.values()) / len(self.workers)
        
        # Calculate average memory usage
        avg_memory = sum(w.memory_usage for w in self.workers.values()) / len(self.workers)
        
        # Get total pending jobs
        total_pending = sum(q.pending_jobs for q in self.queues.values())
        
        # Check if we need to scale up
        should_scale_up = (
            (avg_cpu > self.auto_scaler.scale_up_threshold * 100 or 
             total_pending > self.queue_length_threshold) and
            len(self.workers) < self.auto_scaler.max_workers and
            (current_time - self.auto_scaler.last_scale_up).total_seconds() > self.auto_scaler.scale_up_cooldown
        )
        
        # Check if we need to scale down
        should_scale_down = (
            (avg_cpu < self.auto_scaler.scale_down_threshold * 100 and 
             total_pending < self.queue_length_threshold / 2) and
            len(self.workers) > self.auto_scaler.min_workers and
            (current_time - self.auto_scaler.last_scale_down).total_seconds() > self.auto_scaler.scale_down_cooldown
        )
        
        if should_scale_up:
            await self._scale_up()
        elif should_scale_down:
            await self._scale_down()
    
    async def _scale_up(self):
        """Scale up workers"""
        if len(self.workers) >= self.auto_scaler.max_workers:
            return
        
        worker_id = f"worker-{len(self.workers) + 1}"
        await self._start_worker(worker_id)
        
        self.auto_scaler.last_scale_up = datetime.utcnow()
        logger.info(f"Scaled up to {len(self.workers)} workers")
    
    async def _scale_down(self):
        """Scale down workers"""
        if len(self.workers) <= self.auto_scaler.min_workers:
            return
        
        # Find least busy worker
        least_busy_worker = min(
            self.workers.values(),
            key=lambda w: (w.cpu_usage, w.memory_usage, w.jobs_processed)
        )
        
        await self._stop_worker(least_busy_worker.worker_id)
        
        self.auto_scaler.last_scale_down = datetime.utcnow()
        logger.info(f"Scaled down to {len(self.workers)} workers")
    
    async def _start_worker(self, worker_id: str):
        """Start a new worker"""
        try:
            # Create worker task
            worker_task = asyncio.create_task(self._worker_loop(worker_id))
            self.worker_processes[worker_id] = worker_task
            self.worker_start_time[worker_id] = datetime.utcnow()
            
            logger.info(f"Started worker {worker_id}")
            
        except Exception as e:
            logger.error(f"Failed to start worker {worker_id}: {str(e)}")
    
    async def _stop_worker(self, worker_id: str):
        """Stop a worker"""
        try:
            if worker_id in self.worker_processes:
                worker_task = self.worker_processes[worker_id]
                worker_task.cancel()
                
                try:
                    await worker_task
                except asyncio.CancelledError:
                    pass
                
                del self.worker_processes[worker_id]
                del self.worker_start_time[worker_id]
                
                if worker_id in self.workers:
                    del self.workers[worker_id]
                
                logger.info(f"Stopped worker {worker_id}")
                
        except Exception as e:
            logger.error(f"Failed to stop worker {worker_id}: {str(e)}")
    
    async def _stop_all_workers(self):
        """Stop all workers"""
        for worker_id in list(self.worker_processes.keys()):
            await self._stop_worker(worker_id)
    
    async def _worker_loop(self, worker_id: str):
        """Worker main loop"""
        logger.info(f"Worker {worker_id} started")
        
        try:
            # Initialize file processor
            file_processor = AsyncFileProcessor()
            await file_processor.start_workers(1)
            
            while True:
                try:
                    # Process jobs
                    await self._process_jobs(worker_id, file_processor)
                    await asyncio.sleep(1)  # Small delay between job checks
                    
                except Exception as e:
                    logger.error(f"Worker {worker_id} error: {str(e)}")
                    await asyncio.sleep(5)  # Wait before retrying
                    
        except asyncio.CancelledError:
            logger.info(f"Worker {worker_id} cancelled")
        except Exception as e:
            logger.error(f"Worker {worker_id} fatal error: {str(e)}")
        finally:
            # Cleanup
            try:
                await file_processor.stop_workers()
            except:
                pass
    
    async def _process_jobs(self, worker_id: str, file_processor: AsyncFileProcessor):
        """Process jobs from queues"""
        if not self.redis_cluster:
            return
        
        try:
            # Get job from queue
            job_id = await self.redis_cluster.rpop("file_processing:pending")
            if not job_id:
                return
            
            # Update worker metrics
            if worker_id in self.workers:
                self.workers[worker_id].jobs_processed += 1
                self.workers[worker_id].last_activity = datetime.utcnow()
            
            # Process job (simplified)
            logger.info(f"Worker {worker_id} processing job {job_id}")
            
            # Simulate job processing
            await asyncio.sleep(1)
            
            # Mark job as completed
            await self.redis_cluster.lpush("file_processing:completed", job_id)
            
        except Exception as e:
            logger.error(f"Worker {worker_id} job processing error: {str(e)}")
            
            # Update error metrics
            if worker_id in self.workers:
                self.workers[worker_id].jobs_failed += 1
                self.workers[worker_id].error_count += 1
    
    async def _store_metrics(self):
        """Store metrics in Redis"""
        if not self.redis_cluster:
            return
        
        try:
            # Store worker metrics
            worker_metrics = {
                worker_id: worker.to_dict() 
                for worker_id, worker in self.workers.items()
            }
            
            await self.redis_cluster.hset(
                "monitoring:workers",
                mapping={"metrics": json.dumps(worker_metrics)}
            )
            
            # Store queue metrics
            queue_metrics = {
                queue_name: queue.to_dict() 
                for queue_name, queue in self.queues.items()
            }
            
            await self.redis_cluster.hset(
                "monitoring:queues",
                mapping={"metrics": json.dumps(queue_metrics)}
            )
            
        except Exception as e:
            logger.error(f"Failed to store metrics: {str(e)}")
    
    async def get_metrics(self) -> Dict[str, Any]:
        """Get current metrics"""
        return {
            'workers': {worker_id: worker.to_dict() for worker_id, worker in self.workers.items()},
            'queues': {queue_name: queue.to_dict() for queue_name, queue in self.queues.items()},
            'auto_scaler': {
                'min_workers': self.auto_scaler.min_workers,
                'max_workers': self.auto_scaler.max_workers,
                'current_workers': len(self.workers),
                'scale_up_threshold': self.auto_scaler.scale_up_threshold,
                'scale_down_threshold': self.auto_scaler.scale_down_threshold
            },
            'monitoring': {
                'is_active': self.is_monitoring,
                'last_updated': datetime.utcnow().isoformat()
            }
        }


# Global queue monitor instance
queue_monitor = QueueMonitor()


async def get_queue_monitor() -> QueueMonitor:
    """Get queue monitor instance"""
    return queue_monitor
