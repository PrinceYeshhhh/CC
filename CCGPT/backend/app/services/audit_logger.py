"""
Comprehensive Audit Logging Service
Enterprise-grade audit logging for compliance and security
"""

import asyncio
import logging
from typing import Dict, Any, Optional, Union, List
from dataclasses import dataclass, asdict
from enum import Enum
import json
import uuid
from datetime import datetime, timedelta
import structlog
import hashlib
import ipaddress

from app.core.config import settings
from app.services.redis_cluster import get_redis_cluster
from app.services.encryption_service import get_encryption_service

logger = structlog.get_logger()


class AuditEventType(Enum):
    """Audit event types"""
    # Authentication events
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILURE = "login_failure"
    LOGOUT = "logout"
    PASSWORD_CHANGE = "password_change"
    PASSWORD_RESET = "password_reset"
    
    # Authorization events
    PERMISSION_GRANTED = "permission_granted"
    PERMISSION_DENIED = "permission_denied"
    ROLE_ASSIGNED = "role_assigned"
    ROLE_REVOKED = "role_revoked"
    
    # Data access events
    DATA_READ = "data_read"
    DATA_CREATE = "data_create"
    DATA_UPDATE = "data_update"
    DATA_DELETE = "data_delete"
    DATA_EXPORT = "data_export"
    DATA_IMPORT = "data_import"
    
    # System events
    SYSTEM_START = "system_start"
    SYSTEM_STOP = "system_stop"
    CONFIG_CHANGE = "config_change"
    SECURITY_EVENT = "security_event"
    
    # File operations
    FILE_UPLOAD = "file_upload"
    FILE_DOWNLOAD = "file_download"
    FILE_DELETE = "file_delete"
    
    # API events
    API_ACCESS = "api_access"
    API_ERROR = "api_error"
    
    # Chat events
    CHAT_START = "chat_start"
    CHAT_END = "chat_end"
    MESSAGE_SENT = "message_sent"
    MESSAGE_RECEIVED = "message_received"


class AuditSeverity(Enum):
    """Audit severity levels"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class AuditEvent:
    """Audit event definition"""
    event_id: str
    event_type: AuditEventType
    severity: AuditSeverity
    timestamp: datetime
    user_id: Optional[str]
    session_id: Optional[str]
    ip_address: Optional[str]
    user_agent: Optional[str]
    resource: Optional[str]
    action: str
    details: Dict[str, Any]
    result: str  # success, failure, error
    error_message: Optional[str] = None
    workspace_id: Optional[str] = None
    request_id: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'event_id': self.event_id,
            'event_type': self.event_type.value,
            'severity': self.severity.value,
            'timestamp': self.timestamp.isoformat(),
            'user_id': self.user_id,
            'session_id': self.session_id,
            'ip_address': self.ip_address,
            'user_agent': self.user_agent,
            'resource': self.resource,
            'action': self.action,
            'details': self.details,
            'result': self.result,
            'error_message': self.error_message,
            'workspace_id': self.workspace_id,
            'request_id': self.request_id
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AuditEvent':
        return cls(
            event_id=data['event_id'],
            event_type=AuditEventType(data['event_type']),
            severity=AuditSeverity(data['severity']),
            timestamp=datetime.fromisoformat(data['timestamp']),
            user_id=data.get('user_id'),
            session_id=data.get('session_id'),
            ip_address=data.get('ip_address'),
            user_agent=data.get('user_agent'),
            resource=data.get('resource'),
            action=data['action'],
            details=data['details'],
            result=data['result'],
            error_message=data.get('error_message'),
            workspace_id=data.get('workspace_id'),
            request_id=data.get('request_id')
        )


class AuditLogger:
    """Enterprise-grade audit logger"""
    
    def __init__(self):
        self.redis_cluster = None
        self.encryption_service = None
        self.audit_queue = "audit:events"
        self.audit_storage_prefix = "audit:storage"
        self.retention_days = 2555  # 7 years for compliance
        self.batch_size = 100
        self.batch_timeout = 30  # seconds
        
        # Event batching
        self.event_batch = []
        self.batch_lock = asyncio.Lock()
        self.batch_task = None
        
        # Initialize audit logger
        self._initialize_audit_logger()
    
    def _initialize_audit_logger(self):
        """Initialize audit logger"""
        try:
            # Start batch processing
            self.batch_task = asyncio.create_task(self._batch_processor())
            
            logger.info("Audit logger initialized")
            
        except Exception as e:
            logger.error(f"Failed to initialize audit logger: {str(e)}")
            raise
    
    async def _get_services(self):
        """Get required services"""
        if not self.redis_cluster:
            self.redis_cluster = await get_redis_cluster()
        
        if not self.encryption_service:
            self.encryption_service = await get_encryption_service()
    
    async def _batch_processor(self):
        """Process audit events in batches"""
        while True:
            try:
                await asyncio.sleep(self.batch_timeout)
                
                if self.event_batch:
                    async with self.batch_lock:
                        if self.event_batch:
                            await self._process_batch(self.event_batch.copy())
                            self.event_batch.clear()
                            
            except Exception as e:
                logger.error(f"Batch processor error: {str(e)}")
                await asyncio.sleep(5)
    
    async def _process_batch(self, events: List[AuditEvent]):
        """Process a batch of audit events"""
        try:
            await self._get_services()
            
            # Encrypt sensitive data
            encrypted_events = []
            for event in events:
                encrypted_event = await self._encrypt_audit_event(event)
                encrypted_events.append(encrypted_event)
            
            # Store in Redis
            await self._store_audit_events(encrypted_events)
            
            # Log to structured logger
            for event in events:
                self._log_structured_event(event)
            
            logger.info(f"Processed batch of {len(events)} audit events")
            
        except Exception as e:
            logger.error(f"Failed to process audit batch: {str(e)}")
    
    async def _encrypt_audit_event(self, event: AuditEvent) -> Dict[str, Any]:
        """Encrypt sensitive audit event data"""
        try:
            # Encrypt sensitive fields
            sensitive_fields = ['user_id', 'session_id', 'ip_address', 'user_agent', 'details']
            encrypted_data = {}
            
            for field in sensitive_fields:
                value = getattr(event, field)
                if value:
                    if field == 'details' and isinstance(value, dict):
                        # Encrypt details as JSON
                        encrypted_data[field] = await self.encryption_service.encrypt_field(
                            json.dumps(value), f"audit_{field}"
                        )
                    elif isinstance(value, str):
                        encrypted_data[field] = await self.encryption_service.encrypt_field(
                            value, f"audit_{field}"
                        )
                    else:
                        encrypted_data[field] = value
                else:
                    encrypted_data[field] = value
            
            # Create encrypted event
            encrypted_event = event.to_dict()
            encrypted_event.update(encrypted_data)
            encrypted_event['encrypted'] = True
            
            return encrypted_event
            
        except Exception as e:
            logger.error(f"Failed to encrypt audit event: {str(e)}")
            return event.to_dict()
    
    async def _store_audit_events(self, events: List[Dict[str, Any]]):
        """Store audit events in Redis"""
        try:
            if not self.redis_cluster:
                return
            
            # Store events with TTL
            for event in events:
                event_id = event['event_id']
                ttl_seconds = self.retention_days * 24 * 60 * 60
                
                # Store event
                await self.redis_cluster.hset(
                    self.audit_storage_prefix,
                    event_id,
                    json.dumps(event)
                )
                
                # Set TTL
                await self.redis_cluster.expire(
                    f"{self.audit_storage_prefix}:{event_id}",
                    ttl_seconds
                )
            
        except Exception as e:
            logger.error(f"Failed to store audit events: {str(e)}")
    
    def _log_structured_event(self, event: AuditEvent):
        """Log audit event to structured logger"""
        try:
            # Create structured log entry
            log_data = {
                'audit_event': True,
                'event_id': event.event_id,
                'event_type': event.event_type.value,
                'severity': event.severity.value,
                'user_id': event.user_id,
                'session_id': event.session_id,
                'ip_address': event.ip_address,
                'resource': event.resource,
                'action': event.action,
                'result': event.result,
                'workspace_id': event.workspace_id,
                'request_id': event.request_id
            }
            
            # Log based on severity
            if event.severity == AuditSeverity.CRITICAL:
                logger.critical("Audit event", **log_data)
            elif event.severity == AuditSeverity.HIGH:
                logger.error("Audit event", **log_data)
            elif event.severity == AuditSeverity.MEDIUM:
                logger.warning("Audit event", **log_data)
            else:
                logger.info("Audit event", **log_data)
                
        except Exception as e:
            logger.error(f"Failed to log structured event: {str(e)}")
    
    async def log_event(
        self,
        event_type: AuditEventType,
        action: str,
        user_id: str = None,
        session_id: str = None,
        ip_address: str = None,
        user_agent: str = None,
        resource: str = None,
        details: Dict[str, Any] = None,
        result: str = "success",
        error_message: str = None,
        workspace_id: str = None,
        request_id: str = None,
        severity: AuditSeverity = AuditSeverity.LOW
    ):
        """Log an audit event"""
        try:
            # Create audit event
            event = AuditEvent(
                event_id=str(uuid.uuid4()),
                event_type=event_type,
                severity=severity,
                timestamp=datetime.utcnow(),
                user_id=user_id,
                session_id=session_id,
                ip_address=ip_address,
                user_agent=user_agent,
                resource=resource,
                action=action,
                details=details or {},
                result=result,
                error_message=error_message,
                workspace_id=workspace_id,
                request_id=request_id
            )
            
            # Add to batch
            async with self.batch_lock:
                self.event_batch.append(event)
                
                # Process immediately if batch is full
                if len(self.event_batch) >= self.batch_size:
                    await self._process_batch(self.event_batch.copy())
                    self.event_batch.clear()
            
        except Exception as e:
            logger.error(f"Failed to log audit event: {str(e)}")
    
    async def log_authentication(
        self,
        user_id: str,
        action: str,
        result: str,
        ip_address: str = None,
        user_agent: str = None,
        error_message: str = None
    ):
        """Log authentication event"""
        event_type = AuditEventType.LOGIN_SUCCESS if result == "success" else AuditEventType.LOGIN_FAILURE
        severity = AuditSeverity.HIGH if result == "failure" else AuditSeverity.MEDIUM
        
        await self.log_event(
            event_type=event_type,
            action=action,
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            result=result,
            error_message=error_message,
            severity=severity
        )
    
    async def log_data_access(
        self,
        user_id: str,
        action: str,
        resource: str,
        details: Dict[str, Any] = None,
        workspace_id: str = None,
        result: str = "success"
    ):
        """Log data access event"""
        event_type_map = {
            'read': AuditEventType.DATA_READ,
            'create': AuditEventType.DATA_CREATE,
            'update': AuditEventType.DATA_UPDATE,
            'delete': AuditEventType.DATA_DELETE,
            'export': AuditEventType.DATA_EXPORT,
            'import': AuditEventType.DATA_IMPORT
        }
        
        event_type = event_type_map.get(action, AuditEventType.DATA_READ)
        severity = AuditSeverity.MEDIUM if action in ['delete', 'export'] else AuditSeverity.LOW
        
        await self.log_event(
            event_type=event_type,
            action=action,
            user_id=user_id,
            resource=resource,
            details=details,
            workspace_id=workspace_id,
            result=result,
            severity=severity
        )
    
    async def log_security_event(
        self,
        action: str,
        details: Dict[str, Any] = None,
        user_id: str = None,
        ip_address: str = None,
        severity: AuditSeverity = AuditSeverity.HIGH
    ):
        """Log security event"""
        await self.log_event(
            event_type=AuditEventType.SECURITY_EVENT,
            action=action,
            user_id=user_id,
            ip_address=ip_address,
            details=details,
            result="success",
            severity=severity
        )
    
    async def log_api_access(
        self,
        endpoint: str,
        method: str,
        user_id: str = None,
        ip_address: str = None,
        user_agent: str = None,
        status_code: int = None,
        response_time: float = None,
        request_id: str = None
    ):
        """Log API access event"""
        details = {
            'endpoint': endpoint,
            'method': method,
            'status_code': status_code,
            'response_time': response_time
        }
        
        result = "success" if status_code and status_code < 400 else "error"
        severity = AuditSeverity.HIGH if status_code and status_code >= 500 else AuditSeverity.LOW
        
        await self.log_event(
            event_type=AuditEventType.API_ACCESS,
            action=f"{method} {endpoint}",
            user_id=user_id,
            ip_address=ip_address,
            user_agent=user_agent,
            resource=endpoint,
            details=details,
            result=result,
            request_id=request_id,
            severity=severity
        )
    
    async def get_audit_events(
        self,
        user_id: str = None,
        event_type: AuditEventType = None,
        start_date: datetime = None,
        end_date: datetime = None,
        limit: int = 100
    ) -> List[AuditEvent]:
        """Get audit events with filters"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return []
            
            # Get all audit events
            events_data = await self.redis_cluster.hgetall(self.audit_storage_prefix)
            
            events = []
            for event_json in events_data.values():
                try:
                    event_data = json.loads(event_json)
                    event = AuditEvent.from_dict(event_data)
                    
                    # Apply filters
                    if user_id and event.user_id != user_id:
                        continue
                    if event_type and event.event_type != event_type:
                        continue
                    if start_date and event.timestamp < start_date:
                        continue
                    if end_date and event.timestamp > end_date:
                        continue
                    
                    events.append(event)
                    
                except Exception as e:
                    logger.error(f"Failed to parse audit event: {str(e)}")
                    continue
            
            # Sort by timestamp (newest first)
            events.sort(key=lambda e: e.timestamp, reverse=True)
            
            # Apply limit
            return events[:limit]
            
        except Exception as e:
            logger.error(f"Failed to get audit events: {str(e)}")
            return []
    
    async def get_audit_stats(self) -> Dict[str, Any]:
        """Get audit statistics"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return {}
            
            # Get all audit events
            events_data = await self.redis_cluster.hgetall(self.audit_storage_prefix)
            
            stats = {
                'total_events': len(events_data),
                'events_by_type': {},
                'events_by_severity': {},
                'events_by_result': {},
                'events_today': 0,
                'events_this_week': 0,
                'events_this_month': 0
            }
            
            current_time = datetime.utcnow()
            today = current_time.date()
            week_ago = current_time - timedelta(days=7)
            month_ago = current_time - timedelta(days=30)
            
            for event_json in events_data.values():
                try:
                    event_data = json.loads(event_json)
                    event = AuditEvent.from_dict(event_data)
                    
                    # Count by type
                    event_type = event.event_type.value
                    stats['events_by_type'][event_type] = stats['events_by_type'].get(event_type, 0) + 1
                    
                    # Count by severity
                    severity = event.severity.value
                    stats['events_by_severity'][severity] = stats['events_by_severity'].get(severity, 0) + 1
                    
                    # Count by result
                    result = event.result
                    stats['events_by_result'][result] = stats['events_by_result'].get(result, 0) + 1
                    
                    # Count by time period
                    if event.timestamp.date() == today:
                        stats['events_today'] += 1
                    if event.timestamp >= week_ago:
                        stats['events_this_week'] += 1
                    if event.timestamp >= month_ago:
                        stats['events_this_month'] += 1
                    
                except Exception as e:
                    logger.error(f"Failed to parse audit event for stats: {str(e)}")
                    continue
            
            return stats
            
        except Exception as e:
            logger.error(f"Failed to get audit stats: {str(e)}")
            return {}
    
    async def cleanup_old_events(self):
        """Clean up old audit events"""
        try:
            await self._get_services()
            
            if not self.redis_cluster:
                return
            
            # Get all audit events
            events_data = await self.redis_cluster.hgetall(self.audit_storage_prefix)
            
            cutoff_date = datetime.utcnow() - timedelta(days=self.retention_days)
            deleted_count = 0
            
            for event_id, event_json in events_data.items():
                try:
                    event_data = json.loads(event_json)
                    event = AuditEvent.from_dict(event_data)
                    
                    if event.timestamp < cutoff_date:
                        # Delete old event
                        await self.redis_cluster.hdel(self.audit_storage_prefix, event_id)
                        deleted_count += 1
                        
                except Exception as e:
                    logger.error(f"Failed to parse audit event for cleanup: {str(e)}")
                    continue
            
            logger.info(f"Cleaned up {deleted_count} old audit events")
            
        except Exception as e:
            logger.error(f"Failed to cleanup old audit events: {str(e)}")
    
    async def shutdown(self):
        """Shutdown audit logger"""
        try:
            # Process remaining events
            if self.event_batch:
                async with self.batch_lock:
                    if self.event_batch:
                        await self._process_batch(self.event_batch.copy())
                        self.event_batch.clear()
            
            # Cancel batch task
            if self.batch_task:
                self.batch_task.cancel()
                try:
                    await self.batch_task
                except asyncio.CancelledError:
                    pass
            
            logger.info("Audit logger shutdown complete")
            
        except Exception as e:
            logger.error(f"Audit logger shutdown error: {str(e)}")


# Global audit logger instance (lazy initialization)
audit_logger = None

def get_audit_logger_instance():
    """Get or create audit logger instance"""
    global audit_logger
    if audit_logger is None:
        audit_logger = AuditLogger()
    return audit_logger


async def get_audit_logger() -> AuditLogger:
    """Get audit logger instance"""
    return get_audit_logger_instance()
