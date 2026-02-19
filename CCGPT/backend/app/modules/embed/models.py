# Re-export models used by embed module. Single source: app.models.
from app.models.user import User

__all__ = ["User"]
