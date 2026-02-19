"""
Alerting System for Proactive Monitoring
Enterprise-grade alerting with multiple notification channels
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
import smtplib
import httpx
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from app.core.config import settings
from app.services.redis_cluster import get_redis_cluster
from app.services.audit_logger import get_audit_logger
from app.services.tracing_service import get_tracing_service

logger = structlog.get_logger()


class AlertSeverity(Enum):
    """Alert severity levels"""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AlertStatus(Enum):
    """Alert status"""
    ACTIVE = "active"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"
    SUPPRESSED = "suppressed"


class NotificationChannel(Enum):
    """Notification channels"""
    EMAIL = "email"
    SLACK = "slack"
    WEBHOOK = "webhook"
    SMS = "sms"
    PAGERDUTY = "pagerduty"


@dataclass
class AlertRule:
    """Alert rule definition"""
    rule_id: str
    name: str
    description: str
    metric_name: str
    condition: str  # e.g., "cpu_usage > 80"
    threshold: float
    severity: AlertSeverity
    channels: List[NotificationChannel]
    cooldown_minutes: int = 15
    is_enabled: bool = True
    created_at: datetime = None
    last_triggered: Optional[datetime] = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.utcnow()
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'rule_id': self.rule_id,
            'name': self.name,
            'description': self.description,
            'metric_name': self.metric_name,
            'condition': self.condition,
            'threshold': self.threshold,
            'severity': self.severity.value,
            'channels': [ch.value for ch in self.channels],
            'cooldown_minutes': self.cooldown_minutes,
            'is_enabled': self.is_enabled,
            'created_at': self.created_at.isoformat(),
            'last_triggered': self.last_triggered.isoformat() if self.last_triggered else None
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AlertRule':
        return cls(
            rule_id=data['rule_id'],
            name=data['name'],
            description=data['description'],
            metric_name=data['metric_name'],
            condition=data['condition'],
            threshold=data['threshold'],
            severity=AlertSeverity(data['severity']),
            channels=[NotificationChannel(ch) for ch in data['channels']],
            cooldown_minutes=data['cooldown_minutes'],
            is_enabled=data['is_enabled'],
            created_at=datetime.fromisoformat(data['created_at']),
            last_triggered=datetime.fromisoformat(data['last_triggered']) if data.get('last_triggered') else None
        )


@dataclass
class Alert:
    """Alert instance"""
    alert_id: str
    rule_id: str
    severity: AlertSeverity
    message: str
    details: Dict[str, Any]
    status: AlertStatus
    created_at: datetime
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    acknowledged_by: Optional[str] = None
    resolved_by: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'alert_id': self.alert_id,
            'rule_id': self.rule_id,
            'severity': self.severity.value,
            'message': self.message,
            'details': self.details,
            'status': self.status.value,
            'created_at': self.created_at.isoformat(),
            'acknowledged_at': self.acknowledged_at.isoformat() if self.acknowledged_at else None,
            'resolved_at': self.resolved_at.isoformat() if self.resolved_at else None,
            'acknowledged_by': self.acknowledged_by,
            'resolved_by': self.resolved_by
        }


@dataclass
class NotificationConfig:
    """Notification configuration"""
    channel: NotificationChannel
    enabled: bool
    config: Dict[str, Any]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'channel': self.channel.value,
            'enabled': self.enabled,
            'config': self.config
        }


class AlertingService:
    """Enterprise-grade alerting service"""
    
    def __init__(self):
        self.redis_cluster = None
        self.audit_logger = None
        self.tracing_service = None
        
        # Storage prefixes
        self.rules_storage_prefix = "alerting:rules"
        self.alerts_storage_prefix = "alerting:alerts"
        self.metrics_storage_prefix = "alerting:metrics"
        
        # Alert rules and notifications
        self.alert_rules: Dict[str, AlertRule] = {}
        self.notification_configs: Dict[NotificationChannel, NotificationConfig] = {}
        
        # Monitoring
        self.monitoring_interval = 30  # seconds
        self.is_monitoring = False
        self.monitor_task = None
        
        # Initialize alerting service
        self._initialize_alerting()
    
    def _initialize_alerting(self):
        """Initialize alerting service"""
        try:
            # Load default alert rules
            self._load_default_rules()
            
            # Load notification configs
            self._load_notification_configs()
            
            logger.info("Alerting service initialized")
            
        except Exception as e:
            logger.error(f"Failed to initialize alerting service: {str(e)}")
            raise
    
    def _load_default_rules(self):
        """Load default alert rules"""
        default_rules = [
            AlertRule(
                rule_id="high_cpu_usage",
                name="High CPU Usage",
                description="CPU usage exceeds 80%",
                metric_name="cpu_usage",
                condition="cpu_usage > 80",
                threshold=80.0,
                severity=AlertSeverity.WARNING,
                channels=[NotificationChannel.EMAIL, NotificationChannel.SLACK],
                cooldown_minutes=15
            ),
            AlertRule(
                rule_id="high_memory_usage",
                name="High Memory Usage",
                description="Memory usage exceeds 85%",
                metric_name="memory_usage",
                condition="memory_usage > 85",
                threshold=85.0,
                severity=AlertSeverity.WARNING,
                channels=[NotificationChannel.EMAIL, NotificationChannel.SLACK],
                cooldown_minutes=15
            ),
            AlertRule(
                rule_id="database_connection_errors",
                name="Database Connection Errors",
                description="Database connection error rate exceeds 10%",
                metric_name="db_error_rate",
                condition="db_error_rate > 10",
                threshold=10.0,
                severity=AlertSeverity.ERROR,
                channels=[NotificationChannel.EMAIL, NotificationChannel.SLACK, NotificationChannel.PAGERDUTY],
                cooldown_minutes=5
            ),
            AlertRule(
                rule_id="api_error_rate",
                name="High API Error Rate",
                description="API error rate exceeds 5%",
                metric_name="api_error_rate",
                condition="api_error_rate > 5",
                threshold=5.0,
                severity=AlertSeverity.ERROR,
                channels=[NotificationChannel.EMAIL, NotificationChannel.SLACK],
                cooldown_minutes=10
            ),
            AlertRule(
                rule_id="queue_backlog",
                name="Queue Backlog",
                description="Queue pending jobs exceed 1000",
                metric_name="queue_pending",
                condition="queue_pending > 1000",
                threshold=1000.0,
                severity=AlertSeverity.WARNING,
                channels=[NotificationChannel.EMAIL, NotificationChannel.SLACK],
                cooldown_minutes=30
            ),
            AlertRule(
                rule_id="disk_space_low",
                name="Low Disk Space",
                description="Disk space usage exceeds 90%",
                metric_name="disk_usage",
                condition="disk_usage > 90",
                threshold=90.0,
                severity=AlertSeverity.CRITICAL,
                channels=[NotificationChannel.EMAIL, NotificationChannel.SLACK, NotificationChannel.PAGERDUTY],
                cooldown_minutes=5
            )
        ]
        
        for rule in default_rules:
            self.alert_rules[rule.rule_id] = rule
    
    def _load_notification_configs(self):
        """Load notification configurations"""
        # Email configuration
        self.notification_configs[NotificationChannel.EMAIL] = NotificationConfig(
            channel=NotificationChannel.EMAIL,
            enabled=getattr(settings, 'ALERT_EMAIL_ENABLED', True),
            config={
                'smtp_host': getattr(settings, 'SMTP_HOST', 'localhost'),
                'smtp_port': getattr(settings, 'SMTP_PORT', 587),
                'smtp_username': getattr(settings, 'SMTP_USERNAME', ''),
                'smtp_password': getattr(settings, 'SMTP_PASSWORD', ''),
                'from_email': getattr(settings, 'ALERT_FROM_EMAIL', 'alerts@example.com'),
                'to_emails': getattr(settings, 'ALERT_TO_EMAILS', ['admin@example.com']),
                'use_tls': getattr(settings, 'SMTP_USE_TLS', True)
            }
        )
        
        # Slack configuration
        self.notification_configs[NotificationChannel.SLACK] = NotificationConfig(
            channel=NotificationChannel.SLACK,
            enabled=getattr(settings, 'ALERT_SLACK_ENABLED', False),
            config={
                'webhook_url': getattr(settings, 'SLACK_WEBHOOK_URL', ''),
                'channel': getattr(settings, 'SLACK_ALERT_CHANNEL', '#alerts'),
                'username': getattr(settings, 'SLACK_BOT_USERNAME', 'AlertBot')
            }
        )
        
        # Webhook configuration
        self.notification_configs[NotificationChannel.WEBHOOK] = NotificationConfig(
            channel=NotificationChannel.WEBHOOK,
            enabled=getattr(settings, 'ALERT_WEBHOOK_ENABLED', False),
            config={
                'webhook_url': getattr(settings, 'ALERT_WEBHOOK_URL', ''),
                'headers': getattr(settings, 'ALERT_WEBHOOK_HEADERS', {}),
                'timeout': getattr(settings, 'ALERT_WEBHOOK_TIMEOUT', 30)
            }
        )
        
        # PagerDuty configuration
        self.notification_configs[NotificationChannel.PAGERDUTY] = NotificationConfig(
            channel=NotificationChannel.PAGERDUTY,
            enabled=getattr(settings, 'ALERT_PAGERDUTY_ENABLED', False),
            config={
                'integration_key': getattr(settings, 'PAGERDUTY_INTEGRATION_KEY', ''),
                'api_url': 'https://events.pagerduty.com/v2/enqueue'
            }
        )
    
    async def start_monitoring(self):
        """Start alert monitoring"""
        if self.is_monitoring:
            logger.warning("Alert monitoring already started")
            return
        
        self.redis_cluster = await get_redis_cluster()
        self.audit_logger = await get_audit_logger()
        self.tracing_service = await get_tracing_service()
        
        self.is_monitoring = True
        self.monitor_task = asyncio.create_task(self._monitoring_loop())
        
        logger.info("Alert monitoring started")
    
    async def stop_monitoring(self):
        """Stop alert monitoring"""
        if not self.is_monitoring:
            return
        
        self.is_monitoring = False
        
        if self.monitor_task:
            self.monitor_task.cancel()
            try:
                await self.monitor_task
            except asyncio.CancelledError:
                pass
        
        logger.info("Alert monitoring stopped")
    
    async def _monitoring_loop(self):
        """Main monitoring loop"""
        while self.is_monitoring:
            try:
                # Collect metrics
                await self._collect_metrics()
                
                # Check alert rules
                await self._check_alert_rules()
                
                # Wait for next interval
                await asyncio.sleep(self.monitoring_interval)
                
            except Exception as e:
                logger.error(f"Monitoring loop error: {str(e)}")
                await asyncio.sleep(5)
    
    async def _collect_metrics(self):
        """Collect system metrics"""
        try:
            if not self.redis_cluster:
                return
            
            # Collect basic system metrics
            import psutil
            
            metrics = {
                'cpu_usage': psutil.cpu_percent(interval=1),
                'memory_usage': psutil.virtual_memory().percent,
                'disk_usage': psutil.disk_usage('/').percent,
                'timestamp': datetime.utcnow().isoformat()
            }
            
            # Store metrics
            await self.redis_cluster.hset(
                self.metrics_storage_prefix,
                "system_metrics",
                json.dumps(metrics)
            )
            
            # Collect application metrics
            await self._collect_application_metrics()
            
        except Exception as e:
            logger.error(f"Failed to collect metrics: {str(e)}")
    
    async def _collect_application_metrics(self):
        """Collect application-specific metrics"""
        try:
            if not self.redis_cluster:
                return
            
            # Get queue metrics
            queue_metrics = await self.redis_cluster.hgetall("monitoring:queues")
            
            # Get tracing stats
            tracing_stats = await self.tracing_service.get_tracing_stats()
            
            # Get audit stats
            audit_stats = await self.audit_logger.get_audit_stats()
            
            app_metrics = {
                'queue_metrics': queue_metrics,
                'tracing_stats': tracing_stats,
                'audit_stats': audit_stats,
                'timestamp': datetime.utcnow().isoformat()
            }
            
            await self.redis_cluster.hset(
                self.metrics_storage_prefix,
                "app_metrics",
                json.dumps(app_metrics)
            )
            
        except Exception as e:
            logger.error(f"Failed to collect application metrics: {str(e)}")
    
    async def _check_alert_rules(self):
        """Check all alert rules"""
        try:
            if not self.redis_cluster:
                return
            
            # Get current metrics
            system_metrics_data = await self.redis_cluster.hget(self.metrics_storage_prefix, "system_metrics")
            app_metrics_data = await self.redis_cluster.hget(self.metrics_storage_prefix, "app_metrics")
            
            if not system_metrics_data and not app_metrics_data:
                return
            
            system_metrics = json.loads(system_metrics_data) if system_metrics_data else {}
            app_metrics = json.loads(app_metrics_data) if app_metrics_data else {}
            
            # Check each rule
            for rule in self.alert_rules.values():
                if not rule.is_enabled:
                    continue
                
                # Check cooldown
                if rule.last_triggered:
                    cooldown_end = rule.last_triggered + timedelta(minutes=rule.cooldown_minutes)
                    if datetime.utcnow() < cooldown_end:
                        continue
                
                # Evaluate rule
                if await self._evaluate_rule(rule, system_metrics, app_metrics):
                    await self._trigger_alert(rule, system_metrics, app_metrics)
                    
        except Exception as e:
            logger.error(f"Failed to check alert rules: {str(e)}")
    
    async def _evaluate_rule(self, rule: AlertRule, system_metrics: Dict[str, Any], app_metrics: Dict[str, Any]) -> bool:
        """Evaluate an alert rule"""
        try:
            # Get metric value
            metric_value = None
            
            if rule.metric_name in system_metrics:
                metric_value = system_metrics[rule.metric_name]
            elif rule.metric_name in app_metrics:
                metric_value = app_metrics[rule.metric_name]
            else:
                # Try to extract from nested metrics
                metric_value = self._extract_nested_metric(app_metrics, rule.metric_name)
            
            if metric_value is None:
                return False
            
            # Evaluate condition
            if rule.condition == f"{rule.metric_name} > {rule.threshold}":
                return metric_value > rule.threshold
            elif rule.condition == f"{rule.metric_name} < {rule.threshold}":
                return metric_value < rule.threshold
            elif rule.condition == f"{rule.metric_name} >= {rule.threshold}":
                return metric_value >= rule.threshold
            elif rule.condition == f"{rule.metric_name} <= {rule.threshold}":
                return metric_value <= rule.threshold
            elif rule.condition == f"{rule.metric_name} == {rule.threshold}":
                return metric_value == rule.threshold
            else:
                # Custom condition evaluation
                return self._evaluate_custom_condition(rule.condition, metric_value, rule.threshold)
                
        except Exception as e:
            logger.error(f"Failed to evaluate rule {rule.rule_id}: {str(e)}")
            return False
    
    def _extract_nested_metric(self, metrics: Dict[str, Any], metric_name: str) -> Optional[float]:
        """Extract metric from nested structure"""
        try:
            # Handle common nested metrics
            if metric_name == "queue_pending":
                queue_metrics = metrics.get('queue_metrics', {})
                if 'file_processing' in queue_metrics:
                    file_metrics = json.loads(queue_metrics['file_processing'])
                    return file_metrics.get('pending_jobs', 0)
            
            elif metric_name == "api_error_rate":
                tracing_stats = metrics.get('tracing_stats', {})
                return tracing_stats.get('error_rate', 0) * 100  # Convert to percentage
            
            elif metric_name == "db_error_rate":
                # This would need to be implemented based on your database monitoring
                return 0
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to extract nested metric {metric_name}: {str(e)}")
            return None
    
    def _evaluate_custom_condition(self, condition: str, metric_value: float, threshold: float) -> bool:
        """Evaluate custom condition"""
        try:
            # Simple custom condition evaluation
            # In a real implementation, you'd use a proper expression evaluator
            if ">" in condition:
                return metric_value > threshold
            elif "<" in condition:
                return metric_value < threshold
            elif ">=" in condition:
                return metric_value >= threshold
            elif "<=" in condition:
                return metric_value <= threshold
            elif "==" in condition:
                return metric_value == threshold
            else:
                return False
                
        except Exception as e:
            logger.error(f"Failed to evaluate custom condition: {str(e)}")
            return False
    
    async def _trigger_alert(self, rule: AlertRule, system_metrics: Dict[str, Any], app_metrics: Dict[str, Any]):
        """Trigger an alert"""
        try:
            # Create alert
            alert = Alert(
                alert_id=str(uuid.uuid4()),
                rule_id=rule.rule_id,
                severity=rule.severity,
                message=f"{rule.name}: {rule.description}",
                details={
                    'metric_name': rule.metric_name,
                    'metric_value': system_metrics.get(rule.metric_name) or app_metrics.get(rule.metric_name),
                    'threshold': rule.threshold,
                    'condition': rule.condition,
                    'system_metrics': system_metrics,
                    'app_metrics': app_metrics
                },
                status=AlertStatus.ACTIVE,
                created_at=datetime.utcnow()
            )
            
            # Store alert
            await self._store_alert(alert)
            
            # Send notifications
            await self._send_notifications(alert, rule)
            
            # Update rule last triggered
            rule.last_triggered = datetime.utcnow()
            await self._store_rule(rule)
            
            # Log audit event
            await self.audit_logger.log_security_event(
                action="alert_triggered",
                details={
                    'alert_id': alert.alert_id,
                    'rule_id': rule.rule_id,
                    'severity': rule.severity.value,
                    'message': alert.message
                },
                severity=rule.severity
            )
            
            logger.warning(f"Alert triggered: {alert.message}")
            
        except Exception as e:
            logger.error(f"Failed to trigger alert: {str(e)}")
    
    async def _store_alert(self, alert: Alert):
        """Store alert in Redis"""
        try:
            if not self.redis_cluster:
                return
            
            await self.redis_cluster.hset(
                self.alerts_storage_prefix,
                alert.alert_id,
                json.dumps(alert.to_dict())
            )
            
        except Exception as e:
            logger.error(f"Failed to store alert: {str(e)}")
    
    async def _store_rule(self, rule: AlertRule):
        """Store rule in Redis"""
        try:
            if not self.redis_cluster:
                return
            
            await self.redis_cluster.hset(
                self.rules_storage_prefix,
                rule.rule_id,
                json.dumps(rule.to_dict())
            )
            
        except Exception as e:
            logger.error(f"Failed to store rule: {str(e)}")
    
    async def _send_notifications(self, alert: Alert, rule: AlertRule):
        """Send notifications for alert"""
        try:
            for channel in rule.channels:
                config = self.notification_configs.get(channel)
                if not config or not config.enabled:
                    continue
                
                if channel == NotificationChannel.EMAIL:
                    await self._send_email_notification(alert, config)
                elif channel == NotificationChannel.SLACK:
                    await self._send_slack_notification(alert, config)
                elif channel == NotificationChannel.WEBHOOK:
                    await self._send_webhook_notification(alert, config)
                elif channel == NotificationChannel.PAGERDUTY:
                    await self._send_pagerduty_notification(alert, config)
                    
        except Exception as e:
            logger.error(f"Failed to send notifications: {str(e)}")
    
    async def _send_email_notification(self, alert: Alert, config: NotificationConfig):
        """Send email notification"""
        try:
            msg = MIMEMultipart()
            msg['From'] = config.config['from_email']
            msg['To'] = ', '.join(config.config['to_emails'])
            msg['Subject'] = f"ALERT: {alert.message}"
            
            body = f"""
            Alert Details:
            - Alert ID: {alert.alert_id}
            - Severity: {alert.severity.value.upper()}
            - Message: {alert.message}
            - Time: {alert.created_at.isoformat()}
            - Details: {json.dumps(alert.details, indent=2)}
            """
            
            msg.attach(MIMEText(body, 'plain'))
            
            # Send email
            server = smtplib.SMTP(config.config['smtp_host'], config.config['smtp_port'])
            if config.config['use_tls']:
                server.starttls()
            
            if config.config['smtp_username']:
                server.login(config.config['smtp_username'], config.config['smtp_password'])
            
            server.send_message(msg)
            server.quit()
            
            logger.info(f"Email notification sent for alert {alert.alert_id}")
            
        except Exception as e:
            logger.error(f"Failed to send email notification: {str(e)}")
    
    async def _send_slack_notification(self, alert: Alert, config: NotificationConfig):
        """Send Slack notification"""
        try:
            webhook_url = config.config['webhook_url']
            if not webhook_url:
                return
            
            # Create Slack message
            color = {
                'info': '#36a64f',
                'warning': '#ff9500',
                'error': '#ff0000',
                'critical': '#8b0000'
            }.get(alert.severity.value, '#36a64f')
            
            payload = {
                'channel': config.config['channel'],
                'username': config.config['username'],
                'attachments': [{
                    'color': color,
                    'title': f"ALERT: {alert.message}",
                    'fields': [
                        {'title': 'Alert ID', 'value': alert.alert_id, 'short': True},
                        {'title': 'Severity', 'value': alert.severity.value.upper(), 'short': True},
                        {'title': 'Time', 'value': alert.created_at.isoformat(), 'short': True},
                        {'title': 'Details', 'value': json.dumps(alert.details, indent=2), 'short': False}
                    ]
                }]
            }
            
            # Send to Slack (non-blocking)
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(webhook_url, json=payload)
                response.raise_for_status()
            logger.info(f"Slack notification sent for alert {alert.alert_id}")
            
        except Exception as e:
            logger.error(f"Failed to send Slack notification: {str(e)}")
    
    async def _send_webhook_notification(self, alert: Alert, config: NotificationConfig):
        """Send webhook notification"""
        try:
            webhook_url = config.config['webhook_url']
            if not webhook_url:
                return
            
            headers = config.config.get('headers', {})
            timeout = config.config.get('timeout', 30)
            
            payload = {
                'alert_id': alert.alert_id,
                'rule_id': alert.rule_id,
                'severity': alert.severity.value,
                'message': alert.message,
                'details': alert.details,
                'created_at': alert.created_at.isoformat()
            }
            
            # Send webhook (non-blocking)
            async with httpx.AsyncClient(timeout=float(timeout)) as client:
                response = await client.post(webhook_url, json=payload, headers=headers)
                response.raise_for_status()
            logger.info(f"Webhook notification sent for alert {alert.alert_id}")
            
        except Exception as e:
            logger.error(f"Failed to send webhook notification: {str(e)}")
    
    async def _send_pagerduty_notification(self, alert: Alert, config: NotificationConfig):
        """Send PagerDuty notification"""
        try:
            integration_key = config.config['integration_key']
            if not integration_key:
                return
            
            api_url = config.config['api_url']
            
            payload = {
                'routing_key': integration_key,
                'event_action': 'trigger',
                'dedup_key': alert.alert_id,
                'payload': {
                    'summary': alert.message,
                    'severity': alert.severity.value,
                    'source': 'CustomerCareGPT',
                    'timestamp': alert.created_at.isoformat(),
                    'custom_details': alert.details
                }
            }
            
            # Send to PagerDuty (non-blocking)
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(api_url, json=payload)
                response.raise_for_status()
            logger.info(f"PagerDuty notification sent for alert {alert.alert_id}")
            
        except Exception as e:
            logger.error(f"Failed to send PagerDuty notification: {str(e)}")
    
    async def get_active_alerts(self) -> List[Alert]:
        """Get active alerts"""
        try:
            if not self.redis_cluster:
                return []
            
            alerts_data = await self.redis_cluster.hgetall(self.alerts_storage_prefix)
            
            alerts = []
            for alert_data in alerts_data.values():
                try:
                    alert_dict = json.loads(alert_data)
                    if alert_dict['status'] == 'active':
                        alert = Alert(
                            alert_id=alert_dict['alert_id'],
                            rule_id=alert_dict['rule_id'],
                            severity=AlertSeverity(alert_dict['severity']),
                            message=alert_dict['message'],
                            details=alert_dict['details'],
                            status=AlertStatus(alert_dict['status']),
                            created_at=datetime.fromisoformat(alert_dict['created_at']),
                            acknowledged_at=datetime.fromisoformat(alert_dict['acknowledged_at']) if alert_dict.get('acknowledged_at') else None,
                            resolved_at=datetime.fromisoformat(alert_dict['resolved_at']) if alert_dict.get('resolved_at') else None,
                            acknowledged_by=alert_dict.get('acknowledged_by'),
                            resolved_by=alert_dict.get('resolved_by')
                        )
                        alerts.append(alert)
                        
                except Exception as e:
                    logger.error(f"Failed to parse alert: {str(e)}")
                    continue
            
            return alerts
            
        except Exception as e:
            logger.error(f"Failed to get active alerts: {str(e)}")
            return []
    
    async def acknowledge_alert(self, alert_id: str, acknowledged_by: str):
        """Acknowledge an alert"""
        try:
            if not self.redis_cluster:
                return False
            
            alert_data = await self.redis_cluster.hget(self.alerts_storage_prefix, alert_id)
            if not alert_data:
                return False
            
            alert_dict = json.loads(alert_data)
            alert_dict['status'] = 'acknowledged'
            alert_dict['acknowledged_at'] = datetime.utcnow().isoformat()
            alert_dict['acknowledged_by'] = acknowledged_by
            
            await self.redis_cluster.hset(
                self.alerts_storage_prefix,
                alert_id,
                json.dumps(alert_dict)
            )
            
            logger.info(f"Alert {alert_id} acknowledged by {acknowledged_by}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to acknowledge alert: {str(e)}")
            return False
    
    async def resolve_alert(self, alert_id: str, resolved_by: str):
        """Resolve an alert"""
        try:
            if not self.redis_cluster:
                return False
            
            alert_data = await self.redis_cluster.hget(self.alerts_storage_prefix, alert_id)
            if not alert_data:
                return False
            
            alert_dict = json.loads(alert_data)
            alert_dict['status'] = 'resolved'
            alert_dict['resolved_at'] = datetime.utcnow().isoformat()
            alert_dict['resolved_by'] = resolved_by
            
            await self.redis_cluster.hset(
                self.alerts_storage_prefix,
                alert_id,
                json.dumps(alert_dict)
            )
            
            logger.info(f"Alert {alert_id} resolved by {resolved_by}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to resolve alert: {str(e)}")
            return False
    
    async def get_alerting_stats(self) -> Dict[str, Any]:
        """Get alerting statistics"""
        try:
            if not self.redis_cluster:
                return {}
            
            # Get all alerts
            alerts_data = await self.redis_cluster.hgetall(self.alerts_storage_prefix)
            
            stats = {
                'total_alerts': len(alerts_data),
                'active_alerts': 0,
                'acknowledged_alerts': 0,
                'resolved_alerts': 0,
                'alerts_by_severity': {},
                'alerts_by_rule': {},
                'alerts_today': 0,
                'alerts_this_week': 0,
                'alerts_this_month': 0
            }
            
            current_time = datetime.utcnow()
            today = current_time.date()
            week_ago = current_time - timedelta(days=7)
            month_ago = current_time - timedelta(days=30)
            
            for alert_data in alerts_data.values():
                try:
                    alert_dict = json.loads(alert_data)
                    status = alert_dict['status']
                    severity = alert_dict['severity']
                    rule_id = alert_dict['rule_id']
                    created_at = datetime.fromisoformat(alert_dict['created_at'])
                    
                    # Count by status
                    if status == 'active':
                        stats['active_alerts'] += 1
                    elif status == 'acknowledged':
                        stats['acknowledged_alerts'] += 1
                    elif status == 'resolved':
                        stats['resolved_alerts'] += 1
                    
                    # Count by severity
                    stats['alerts_by_severity'][severity] = stats['alerts_by_severity'].get(severity, 0) + 1
                    
                    # Count by rule
                    stats['alerts_by_rule'][rule_id] = stats['alerts_by_rule'].get(rule_id, 0) + 1
                    
                    # Count by time period
                    if created_at.date() == today:
                        stats['alerts_today'] += 1
                    if created_at >= week_ago:
                        stats['alerts_this_week'] += 1
                    if created_at >= month_ago:
                        stats['alerts_this_month'] += 1
                    
                except Exception as e:
                    logger.error(f"Failed to parse alert for stats: {str(e)}")
                    continue
            
            return stats
            
        except Exception as e:
            logger.error(f"Failed to get alerting stats: {str(e)}")
            return {}
    
    async def shutdown(self):
        """Shutdown alerting service"""
        try:
            await self.stop_monitoring()
            logger.info("Alerting service shutdown complete")
            
        except Exception as e:
            logger.error(f"Alerting service shutdown error: {str(e)}")


# Global alerting service instance (lazy initialization)
alerting_service = None

def get_alerting_service_instance():
    """Get or create alerting service instance"""
    global alerting_service
    if alerting_service is None:
        alerting_service = AlertingService()
    return alerting_service


async def get_alerting_service() -> AlertingService:
    """Get alerting service instance"""
    return get_alerting_service_instance()
