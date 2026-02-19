"""
LLM provider abstraction for RAG. Single entry point for generation.
Enables future: switch to OpenAI, hybrid routing, cost optimization.
Do not implement multi-model here; keep abstraction clean.
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional


class LLMProvider(ABC):
    """Abstract LLM provider. RAG pipeline uses this, not a specific SDK."""

    @abstractmethod
    async def generate_response_async(
        self,
        user_message: str,
        context: str = "",
        sources: Optional[List[Dict[str, Any]]] = None,
        target_language: Optional[str] = None,
        tone: Optional[str] = None,
        source_type: Optional[str] = None,
        few_shots: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        """
        Generate a single response. Returns dict with at least:
        - content: str
        - tokens_used: Optional[int]
        - model_used: str
        - confidence_score: str
        """
        pass


def get_llm_provider() -> LLMProvider:
    """Factory: returns current default LLM provider (Gemini)."""
    from app.services.gemini_service import GeminiService
    return GeminiService()
