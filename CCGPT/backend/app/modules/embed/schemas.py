# Re-export embed schemas. Single source: app.schemas.embed.
from app.schemas.embed import (
    EmbedCodeBase,
    EmbedCodeCreate,
    EmbedCodeUpdate,
    EmbedCodeResponse,
    WidgetConfig,
    EmbedCodeGenerateRequest,
    EmbedCodeGenerateResponse,
    WidgetAssetCreate,
    WidgetAssetResponse,
    WidgetPreviewRequest,
    WidgetPreviewResponse,
)

__all__ = [
    "EmbedCodeBase",
    "EmbedCodeCreate",
    "EmbedCodeUpdate",
    "EmbedCodeResponse",
    "WidgetConfig",
    "EmbedCodeGenerateRequest",
    "EmbedCodeGenerateResponse",
    "WidgetAssetCreate",
    "WidgetAssetResponse",
    "WidgetPreviewRequest",
    "WidgetPreviewResponse",
]
