# Disaster recovery module archived in enterprise_archive/disaster_recovery.
# Stub so backup_init can import without DR logic (MVP: no disaster recovery API).

import logging

logger = logging.getLogger(__name__)


class DisasterRecoveryService:
    """Stub: disaster recovery disabled for MVP."""

    async def cleanup_old_operations(self):
        pass


disaster_recovery_service = DisasterRecoveryService()
