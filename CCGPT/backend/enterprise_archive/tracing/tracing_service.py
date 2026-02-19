"""
Distributed Tracing Service
Enterprise-grade request tracking and performance monitoring
"""

import asyncio
import logging
from typing import Dict, Any, Optional, Union, List, Callable
from dataclasses import dataclass, asdict
from enum import Enum
import json
import uuid
import time
from datetime import datetime, timedelta
import structlog
import traceback
from contextvars import ContextVar

from app.core.config import settings
from app.services.redis_cluster import get_redis_cluster
from app.services.audit_logger import get_audit_logger

logger = structlog.get_logger()

# Context variables for tracing
trace_context: ContextVar[Optional['TraceContext']] = ContextVar('trace_context', default=None)
span_context: ContextVar[Optional['SpanContext']] = ContextVar('span_context', default=None)


class TraceStatus(Enum):
    """Trace status"""
    SUCCESS = "success"
    ERROR = "error"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class SpanType(Enum):
    """Span types"""
    HTTP_REQUEST = "http_request"
    DATABASE_QUERY = "database_query"
    REDIS_OPERATION = "redis_operation"
    FILE_OPERATION = "file_operation"
    EXTERNAL_API = "external_api"
    BACKGROUND_TASK = "background_task"
    CUSTOM = "custom"


@dataclass
class TraceContext:
    """Trace context for request tracking"""
    trace_id: str
    parent_span_id: Optional[str]
    baggage: Dict[str, str]
    start_time: datetime
    end_time: Optional[datetime] = None
    status: TraceStatus = TraceStatus.SUCCESS
    error_message: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'trace_id': self.trace_id,
            'parent_span_id': self.parent_span_id,
            'baggage': self.baggage,
            'start_time': self.start_time.isoformat(),
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'status': self.status.value,
            'error_message': self.error_message
        }


@dataclass
class SpanContext:
    """Span context for operation tracking"""
    span_id: str
    trace_id: str
    parent_span_id: Optional[str]
    operation_name: str
    span_type: SpanType
    start_time: datetime
    end_time: Optional[datetime] = None
    duration_ms: Optional[float] = None
    status: TraceStatus = TraceStatus.SUCCESS
    error_message: Optional[str] = None
    tags: Dict[str, Any] = None
    logs: List[Dict[str, Any]] = None
    
    def __post_init__(self):
        if self.tags is None:
            self.tags = {}
        if self.logs is None:
            self.logs = []
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'span_id': self.span_id,
            'trace_id': self.trace_id,
            'parent_span_id': self.parent_span_id,
            'operation_name': self.operation_name,
            'span_type': self.span_type.value,
            'start_time': self.start_time.isoformat(),
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'duration_ms': self.duration_ms,
            'status': self.status.value,
            'error_message': self.error_message,
            'tags': self.tags,
            'logs': self.logs
        }


class TracingService:
    """Distributed tracing service"""
    
    def __init__(self):
        self.redis_cluster = None
        self.audit_logger = None
        self.traces_storage_prefix = "tracing:traces"
        self.spans_storage_prefix = "tracing:spans"
        self.retention_hours = 24  # 24 hours retention
        self.batch_size = 100
        self.batch_timeout = 30  # seconds
        
        # Trace batching
        self.trace_batch = []
        self.span_batch = []
        self.batch_lock = asyncio.Lock()
        self.batch_task = None
        
        # Initialize tracing service
        self._initialize_tracing()
    
    def _initialize_tracing(self):
        """Initialize tracing service"""
        try:
            # Start batch processing
            self.batch_task = asyncio.create_task(self._batch_processor())
            
            logger.info("Tracing service initialized")
            
        except Exception as e:
            logger.error(f"Failed to initialize tracing service: {str(e)}")
            raise
    
    async def _get_services(self):
        """Get required services"""
        if not self.redis_cluster:
            self.redis_cluster = await get_redis_cluster()
        
        if not self.audit_logger:
            self.audit_logger = await get_audit_logger()
    
    async def _batch_processor(self):
        """Process traces and spans in batches"""
        while True:
            try:
                await asyncio.sleep(self.batch_timeout)
                
                if self.trace_batch or self.span_batch:
                    async with self.batch_lock:
                        if self.trace_batch:
                            await self._process_trace_batch(self.trace_batch.copy())
                            self.trace_batch.clear()
                        
                        if self.span_batch:
                            await self._process_span_batch(self.span_batch.copy())
                            self.span_batch.clear()
                            
            except Exception as e:
                logger.error(f"Batch processor error: {str(e)}")
                await asyncio.sleep(5)
    
    async def _process_trace_batch(self, traces: List[TraceContext]):
        """Process a batch of traces"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return
            
            # Store traces
            for trace in traces:
                trace_id = trace.trace_id
                ttl_seconds = self.retention_hours * 60 * 60
                
                await self.redis_cluster.hset(
                    self.traces_storage_prefix,
                    trace_id,
                    json.dumps(trace.to_dict())
                )
                
                await self.redis_cluster.expire(
                    f"{self.traces_storage_prefix}:{trace_id}",
                    ttl_seconds
                )
            
            logger.debug(f"Processed batch of {len(traces)} traces")
            
        except Exception as e:
            logger.error(f"Failed to process trace batch: {str(e)}")
    
    async def _process_span_batch(self, spans: List[SpanContext]):
        """Process a batch of spans"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return
            
            # Store spans
            for span in spans:
                span_id = span.span_id
                ttl_seconds = self.retention_hours * 60 * 60
                
                await self.redis_cluster.hset(
                    self.spans_storage_prefix,
                    span_id,
                    json.dumps(span.to_dict())
                )
                
                await self.redis_cluster.expire(
                    f"{self.spans_storage_prefix}:{span_id}",
                    ttl_seconds
                )
            
            logger.debug(f"Processed batch of {len(spans)} spans")
            
        except Exception as e:
            logger.error(f"Failed to process span batch: {str(e)}")
    
    def start_trace(
        self,
        trace_id: str = None,
        parent_span_id: str = None,
        baggage: Dict[str, str] = None
    ) -> TraceContext:
        """Start a new trace"""
        if not trace_id:
            trace_id = str(uuid.uuid4())
        
        trace = TraceContext(
            trace_id=trace_id,
            parent_span_id=parent_span_id,
            baggage=baggage or {},
            start_time=datetime.utcnow()
        )
        
        # Set context
        trace_context.set(trace)
        
        return trace
    
    def end_trace(
        self,
        trace: TraceContext = None,
        status: TraceStatus = TraceStatus.SUCCESS,
        error_message: str = None
    ):
        """End a trace"""
        if not trace:
            trace = trace_context.get()
        
        if trace:
            trace.end_time = datetime.utcnow()
            trace.status = status
            trace.error_message = error_message
            
            # Add to batch
            asyncio.create_task(self._add_trace_to_batch(trace))
    
    async def _add_trace_to_batch(self, trace: TraceContext):
        """Add trace to batch"""
        async with self.batch_lock:
            self.trace_batch.append(trace)
            
            if len(self.trace_batch) >= self.batch_size:
                await self._process_trace_batch(self.trace_batch.copy())
                self.trace_batch.clear()
    
    def start_span(
        self,
        operation_name: str,
        span_type: SpanType = SpanType.CUSTOM,
        parent_span_id: str = None,
        tags: Dict[str, Any] = None
    ) -> SpanContext:
        """Start a new span"""
        # Get current trace
        trace = trace_context.get()
        if not trace:
            # Start new trace if none exists
            trace = self.start_trace()
        
        # Get parent span
        parent_span = span_context.get()
        
        span = SpanContext(
            span_id=str(uuid.uuid4()),
            trace_id=trace.trace_id,
            parent_span_id=parent_span_id or (parent_span.span_id if parent_span else None),
            operation_name=operation_name,
            span_type=span_type,
            start_time=datetime.utcnow(),
            tags=tags or {}
        )
        
        # Set context
        span_context.set(span)
        
        return span
    
    def end_span(
        self,
        span: SpanContext = None,
        status: TraceStatus = TraceStatus.SUCCESS,
        error_message: str = None
    ):
        """End a span"""
        if not span:
            span = span_context.get()
        
        if span:
            span.end_time = datetime.utcnow()
            span.duration_ms = (span.end_time - span.start_time).total_seconds() * 1000
            span.status = status
            span.error_message = error_message
            
            # Add to batch
            asyncio.create_task(self._add_span_to_batch(span))
    
    async def _add_span_to_batch(self, span: SpanContext):
        """Add span to batch"""
        async with self.batch_lock:
            self.span_batch.append(span)
            
            if len(self.span_batch) >= self.batch_size:
                await self._process_span_batch(self.span_batch.copy())
                self.span_batch.clear()
    
    def add_span_tag(self, key: str, value: Any, span: SpanContext = None):
        """Add a tag to a span"""
        if not span:
            span = span_context.get()
        
        if span:
            span.tags[key] = value
    
    def add_span_log(self, message: str, level: str = "info", data: Dict[str, Any] = None, span: SpanContext = None):
        """Add a log to a span"""
        if not span:
            span = span_context.get()
        
        if span:
            log_entry = {
                'timestamp': datetime.utcnow().isoformat(),
                'level': level,
                'message': message,
                'data': data or {}
            }
            span.logs.append(log_entry)
    
    def trace_function(
        self,
        operation_name: str = None,
        span_type: SpanType = SpanType.CUSTOM,
        tags: Dict[str, Any] = None
    ):
        """Decorator for tracing functions"""
        def decorator(func: Callable):
            async def async_wrapper(*args, **kwargs):
                span = self.start_span(
                    operation_name or func.__name__,
                    span_type,
                    tags=tags
                )
                
                try:
                    result = await func(*args, **kwargs)
                    self.end_span(span, TraceStatus.SUCCESS)
                    return result
                except Exception as e:
                    self.end_span(span, TraceStatus.ERROR, str(e))
                    raise
            
            def sync_wrapper(*args, **kwargs):
                span = self.start_span(
                    operation_name or func.__name__,
                    span_type,
                    tags=tags
                )
                
                try:
                    result = func(*args, **kwargs)
                    self.end_span(span, TraceStatus.SUCCESS)
                    return result
                except Exception as e:
                    self.end_span(span, TraceStatus.ERROR, str(e))
                    raise
            
            if asyncio.iscoroutinefunction(func):
                return async_wrapper
            else:
                return sync_wrapper
        
        return decorator
    
    async def get_trace(self, trace_id: str) -> Optional[TraceContext]:
        """Get a trace by ID"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return None
            
            trace_data = await self.redis_cluster.hget(self.traces_storage_prefix, trace_id)
            if not trace_data:
                return None
            
            trace_dict = json.loads(trace_data)
            return TraceContext(
                trace_id=trace_dict['trace_id'],
                parent_span_id=trace_dict.get('parent_span_id'),
                baggage=trace_dict.get('baggage', {}),
                start_time=datetime.fromisoformat(trace_dict['start_time']),
                end_time=datetime.fromisoformat(trace_dict['end_time']) if trace_dict.get('end_time') else None,
                status=TraceStatus(trace_dict['status']),
                error_message=trace_dict.get('error_message')
            )
            
        except Exception as e:
            logger.error(f"Failed to get trace {trace_id}: {str(e)}")
            return None
    
    async def get_trace_spans(self, trace_id: str) -> List[SpanContext]:
        """Get all spans for a trace"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return []
            
            # Get all spans
            spans_data = await self.redis_cluster.hgetall(self.spans_storage_prefix)
            
            spans = []
            for span_data in spans_data.values():
                try:
                    span_dict = json.loads(span_data)
                    if span_dict['trace_id'] == trace_id:
                        span = SpanContext(
                            span_id=span_dict['span_id'],
                            trace_id=span_dict['trace_id'],
                            parent_span_id=span_dict.get('parent_span_id'),
                            operation_name=span_dict['operation_name'],
                            span_type=SpanType(span_dict['span_type']),
                            start_time=datetime.fromisoformat(span_dict['start_time']),
                            end_time=datetime.fromisoformat(span_dict['end_time']) if span_dict.get('end_time') else None,
                            duration_ms=span_dict.get('duration_ms'),
                            status=TraceStatus(span_dict['status']),
                            error_message=span_dict.get('error_message'),
                            tags=span_dict.get('tags', {}),
                            logs=span_dict.get('logs', [])
                        )
                        spans.append(span)
                        
                except Exception as e:
                    logger.error(f"Failed to parse span: {str(e)}")
                    continue
            
            # Sort by start time
            spans.sort(key=lambda s: s.start_time)
            
            return spans
            
        except Exception as e:
            logger.error(f"Failed to get trace spans: {str(e)}")
            return []
    
    async def get_trace_analysis(self, trace_id: str) -> Dict[str, Any]:
        """Get trace analysis and performance metrics"""
        try:
            trace = await self.get_trace(trace_id)
            if not trace:
                return {}
            
            spans = await self.get_trace_spans(trace_id)
            if not spans:
                return {}
            
            # Calculate metrics
            total_duration = (trace.end_time - trace.start_time).total_seconds() * 1000 if trace.end_time else 0
            span_count = len(spans)
            error_count = len([s for s in spans if s.status == TraceStatus.ERROR])
            
            # Find critical path
            critical_path = self._find_critical_path(spans)
            
            # Calculate span statistics
            span_durations = [s.duration_ms for s in spans if s.duration_ms]
            avg_span_duration = sum(span_durations) / len(span_durations) if span_durations else 0
            max_span_duration = max(span_durations) if span_durations else 0
            
            # Group spans by type
            spans_by_type = {}
            for span in spans:
                span_type = span.span_type.value
                if span_type not in spans_by_type:
                    spans_by_type[span_type] = []
                spans_by_type[span_type].append(span)
            
            analysis = {
                'trace_id': trace_id,
                'total_duration_ms': total_duration,
                'span_count': span_count,
                'error_count': error_count,
                'error_rate': error_count / span_count if span_count > 0 else 0,
                'avg_span_duration_ms': avg_span_duration,
                'max_span_duration_ms': max_span_duration,
                'critical_path': critical_path,
                'spans_by_type': {
                    span_type: len(span_list) 
                    for span_type, span_list in spans_by_type.items()
                },
                'status': trace.status.value,
                'start_time': trace.start_time.isoformat(),
                'end_time': trace.end_time.isoformat() if trace.end_time else None
            }
            
            return analysis
            
        except Exception as e:
            logger.error(f"Failed to analyze trace {trace_id}: {str(e)}")
            return {}
    
    def _find_critical_path(self, spans: List[SpanContext]) -> List[str]:
        """Find the critical path through spans"""
        try:
            # Build span tree
            span_map = {span.span_id: span for span in spans}
            root_spans = [span for span in spans if not span.parent_span_id]
            
            if not root_spans:
                return []
            
            # Find longest path
            def find_longest_path(span: SpanContext, path: List[str]) -> List[str]:
                current_path = path + [span.span_id]
                children = [s for s in spans if s.parent_span_id == span.span_id]
                
                if not children:
                    return current_path
                
                longest_child_path = max(
                    [find_longest_path(child, current_path) for child in children],
                    key=len
                )
                
                return longest_child_path
            
            longest_path = find_longest_path(root_spans[0], [])
            return longest_path
            
        except Exception as e:
            logger.error(f"Failed to find critical path: {str(e)}")
            return []
    
    async def get_tracing_stats(self) -> Dict[str, Any]:
        """Get tracing statistics"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return {}
            
            # Get all traces and spans
            traces_data = await self.redis_cluster.hgetall(self.traces_storage_prefix)
            spans_data = await self.redis_cluster.hgetall(self.spans_storage_prefix)
            
            stats = {
                'total_traces': len(traces_data),
                'total_spans': len(spans_data),
                'traces_by_status': {},
                'spans_by_type': {},
                'avg_trace_duration_ms': 0,
                'avg_span_duration_ms': 0,
                'error_rate': 0
            }
            
            # Analyze traces
            trace_durations = []
            for trace_data in traces_data.values():
                try:
                    trace_dict = json.loads(trace_data)
                    status = trace_dict['status']
                    stats['traces_by_status'][status] = stats['traces_by_status'].get(status, 0) + 1
                    
                    if trace_dict.get('end_time'):
                        start_time = datetime.fromisoformat(trace_dict['start_time'])
                        end_time = datetime.fromisoformat(trace_dict['end_time'])
                        duration = (end_time - start_time).total_seconds() * 1000
                        trace_durations.append(duration)
                        
                except Exception as e:
                    logger.error(f"Failed to parse trace for stats: {str(e)}")
                    continue
            
            # Analyze spans
            span_durations = []
            error_count = 0
            for span_data in spans_data.values():
                try:
                    span_dict = json.loads(span_data)
                    span_type = span_dict['span_type']
                    stats['spans_by_type'][span_type] = stats['spans_by_type'].get(span_type, 0) + 1
                    
                    if span_dict.get('duration_ms'):
                        span_durations.append(span_dict['duration_ms'])
                    
                    if span_dict['status'] == 'error':
                        error_count += 1
                        
                except Exception as e:
                    logger.error(f"Failed to parse span for stats: {str(e)}")
                    continue
            
            # Calculate averages
            if trace_durations:
                stats['avg_trace_duration_ms'] = sum(trace_durations) / len(trace_durations)
            
            if span_durations:
                stats['avg_span_duration_ms'] = sum(span_durations) / len(span_durations)
            
            if spans_data:
                stats['error_rate'] = error_count / len(spans_data)
            
            return stats
            
        except Exception as e:
            logger.error(f"Failed to get tracing stats: {str(e)}")
            return {}
    
    async def cleanup_old_data(self):
        """Clean up old traces and spans"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return
            
            # Redis TTL will handle cleanup automatically
            logger.info("Tracing data cleanup completed (handled by Redis TTL)")
            
        except Exception as e:
            logger.error(f"Failed to cleanup tracing data: {str(e)}")
    
    async def shutdown(self):
        """Shutdown tracing service"""
        try:
            # Process remaining batches
            if self.trace_batch or self.span_batch:
                async with self.batch_lock:
                    if self.trace_batch:
                        await self._process_trace_batch(self.trace_batch.copy())
                        self.trace_batch.clear()
                    
                    if self.span_batch:
                        await self._process_span_batch(self.span_batch.copy())
                        self.span_batch.clear()
            
            # Cancel batch task
            if self.batch_task:
                self.batch_task.cancel()
                try:
                    await self.batch_task
                except asyncio.CancelledError:
                    pass
            
            logger.info("Tracing service shutdown complete")
            
        except Exception as e:
            logger.error(f"Tracing service shutdown error: {str(e)}")


# Global tracing service instance (lazy initialization)
tracing_service = None

def get_tracing_service_instance():
    """Get or create tracing service instance"""
    global tracing_service
    if tracing_service is None:
        tracing_service = TracingService()
    return tracing_service


async def get_tracing_service() -> TracingService:
    """Get tracing service instance"""
    return get_tracing_service_instance()


# Convenience functions for common tracing operations
def trace_http_request(endpoint: str, method: str, **tags):
    """Trace HTTP request"""
    return tracing_service.start_span(
        operation_name=f"{method} {endpoint}",
        span_type=SpanType.HTTP_REQUEST,
        tags=tags
    )


def trace_database_query(query: str, **tags):
    """Trace database query"""
    return tracing_service.start_span(
        operation_name="Database Query",
        span_type=SpanType.DATABASE_QUERY,
        tags={**tags, 'query': query}
    )


def trace_redis_operation(operation: str, **tags):
    """Trace Redis operation"""
    return tracing_service.start_span(
        operation_name=f"Redis {operation}",
        span_type=SpanType.REDIS_OPERATION,
        tags=tags
    )


def trace_file_operation(operation: str, file_path: str, **tags):
    """Trace file operation"""
    return tracing_service.start_span(
        operation_name=f"File {operation}",
        span_type=SpanType.FILE_OPERATION,
        tags={**tags, 'file_path': file_path}
    )


def trace_external_api(api_name: str, endpoint: str, **tags):
    """Trace external API call"""
    return tracing_service.start_span(
        operation_name=f"{api_name} API",
        span_type=SpanType.EXTERNAL_API,
        tags={**tags, 'endpoint': endpoint}
    )
