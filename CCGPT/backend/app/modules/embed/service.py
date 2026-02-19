# Re-export embed service. Business logic lives in app.services.embed_service.
# Route → Service → DB; this module exposes the service used by the embed router.
from app.services.embed_service import EmbedService

__all__ = ["EmbedService"]
