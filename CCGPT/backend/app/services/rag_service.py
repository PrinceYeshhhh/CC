"""
RAG (Retrieval-Augmented Generation) service for enhanced query processing
"""

import time
import uuid
from typing import List, Dict, Any, Optional, AsyncGenerator
from sqlalchemy.orm import Session
import structlog

from app.core.config import settings
from app.services.vector_service import VectorService
from app.services.llm_provider import get_llm_provider
from app.services.support_context_service import support_context_service
from app.services.language_service import language_service
from app.utils.cache import analytics_cache
from app.services.embeddings_service import embeddings_service
from app.models.chat import ChatSession, ChatMessage
from app.schemas.rag import RAGQueryResponse, RAGSource, RAGStreamChunk
from app.exceptions import RAGError, LanguageError

logger = structlog.get_logger()


class RAGService:
    """Enhanced RAG service with proper citations and streaming support"""
    
    def __init__(self, db: Session):
        self.db = db
        self.vector_service = VectorService()
        self.llm_provider = get_llm_provider()
    
    async def process_query(
        self,
        workspace_id: str,
        query: str,
        session_id: Optional[str] = None,
        top_k: int = 6,
        target_language: Optional[str] = None
    ) -> RAGQueryResponse:
        """
        Process a RAG query with enhanced prompting and citations
        
        Args:
            workspace_id: Workspace identifier
            query: User query
            session_id: Optional session ID for continuity
            top_k: Number of chunks to retrieve
            target_language: Optional target language for response
        
        Returns:
            RAGQueryResponse with answer, sources, and metadata
        """
        start_time = time.time()
        SLOW_THRESHOLD_SEC = 1.0  # Log warning if any step exceeds this
        knowledge_gap = False

        try:
            # Get or create session
            session = await self._get_or_create_session(workspace_id, session_id)
            
            # Step 1: Detect language if auto-detection is enabled
            detected_language = None
            if settings.AUTO_DETECT_LANGUAGE:
                detected_language = await language_service.detect_language(query)
                logger.info("Language detected", language=detected_language, query_preview=query[:50])
            
            # Use target language or detected language
            response_language = target_language or detected_language or settings.DEFAULT_LANGUAGE
            
            # Step 2: Vector search for relevant chunks (includes embedding + similarity search)
            t_search_start = time.time()
            similar_chunks = await self.vector_service.search_similar_chunks_async(
                query=query,
                workspace_id=workspace_id,
                limit=top_k
            )
            search_time_ms = int((time.time() - t_search_start) * 1000)
            if (time.time() - t_search_start) > SLOW_THRESHOLD_SEC:
                logger.warning("RAG vector search slow", search_time_ms=search_time_ms, workspace_id=workspace_id, query_preview=query[:50])
            try:
                from app.utils.beta_metrics import beta_metrics_store
                if not similar_chunks:
                    beta_metrics_store.record_retrieval_empty()
                else:
                    beta_metrics_store.record_retrieval_used()
            except Exception:
                pass

            # Learning signals: record empty/low similarity for knowledge gaps (product intelligence)
            knowledge_gap = False
            try:
                from app.services.learning_signals_service import record_rag_signal
                knowledge_gap = record_rag_signal(
                    self.db,
                    workspace_id,
                    query,
                    similar_chunks,
                    retrieval_latency_ms=search_time_ms,
                )
            except Exception:
                pass

            # Step 3: Build context with fallback when no documents
            has_docs = bool(similar_chunks)
            if has_docs:
                context_text = self._build_context_with_citations(similar_chunks)
                source_type = "document"
            else:
                context_text = support_context_service.get_generic_customer_service_context(workspace_id)
                source_type = "generic"
            # Cap context length to protect Gemini quota (no token explosion)
            MAX_CONTEXT_CHARS = 12_000
            if len(context_text) > MAX_CONTEXT_CHARS:
                context_text = context_text[:MAX_CONTEXT_CHARS] + "\n\n[Context truncated for length.]"
            prompt = self._build_rag_prompt(query, context_text, similar_chunks, response_language)
            
            # Step 4: Generate response via LLM provider (abstracted; default Gemini)
            t_llm_start = time.time()
            gemini_response = await self.llm_provider.generate_response_async(
                user_message=query,
                context=context_text,
                sources=similar_chunks if has_docs else [],
                target_language=response_language,
                source_type=source_type
            )
            llm_time_ms = int((time.time() - t_llm_start) * 1000)
            if (time.time() - t_llm_start) > SLOW_THRESHOLD_SEC:
                logger.warning("RAG LLM call slow", llm_time_ms=llm_time_ms, workspace_id=workspace_id, query_preview=query[:50])
            
            # Step 4: Extract and format sources
            sources = self._format_sources(similar_chunks)
            
            # Step 5: Save interaction to database
            await self._save_interaction(
                session=session,
                query=query,
                answer=gemini_response["content"],
                sources=sources,
                response_time_ms=int((time.time() - start_time) * 1000),
                tokens_used=gemini_response.get("tokens_used"),
                model_used=gemini_response.get("model_used", "gemini-pro")
            )
            
            # Step 6: Build response
            response_time_ms = int((time.time() - start_time) * 1000)
            total_sec = (time.time() - start_time)
            if total_sec > SLOW_THRESHOLD_SEC:
                logger.warning("RAG total request slow", total_ms=response_time_ms, search_ms=search_time_ms, llm_ms=llm_time_ms, workspace_id=workspace_id)
            logger.info("RAG latency", total_ms=response_time_ms, search_ms=search_time_ms, llm_ms=llm_time_ms, workspace_id=workspace_id, sources_count=len(sources))
            # Chat quality signal logging (for RAG quality and token monitoring)
            logger.info(
                "chat_quality",
                retrieval_latency_ms=search_time_ms,
                llm_latency_ms=llm_time_ms,
                tokens_used=gemini_response.get("tokens_used"),
                retrieval_empty=not has_docs,
                response_length=len(gemini_response.get("content", "")),
                workspace_id=workspace_id,
            )

            return RAGQueryResponse(
                answer=gemini_response["content"],
                sources=sources,
                response_time_ms=response_time_ms,
                session_id=session.session_id,
                tokens_used=gemini_response.get("tokens_used"),
                confidence_score=gemini_response.get("confidence_score", "medium"),
                model_used=gemini_response.get("model_used", "gemini-pro"),
                metadata={
                    "tone": gemini_response.get("tone", "friendly"),
                    "source_type": gemini_response.get("source_type", source_type),
                    "knowledge_gap": knowledge_gap,
                }
            )
            
        except Exception as e:
            try:
                from app.utils.beta_metrics import beta_metrics_store
                beta_metrics_store.record_gemini_failure()
            except Exception:
                pass
            logger.error(
                "RAG query processing failed",
                error=str(e),
                workspace_id=workspace_id,
                query=query[:100]
            )

            # Return fallback response
            return RAGQueryResponse(
                answer="I apologize, but I'm having trouble processing your request right now. Please try again later.",
                sources=[],
                response_time_ms=int((time.time() - start_time) * 1000),
                session_id=session_id or str(uuid.uuid4()),
                tokens_used=0,
                confidence_score="low",
                model_used="fallback",
                metadata={"knowledge_gap": True, "source_type": "fallback"},
            )
    
    async def process_query_stream(
        self,
        workspace_id: str,
        query: str,
        session_id: Optional[str] = None,
        top_k: int = 6
    ) -> AsyncGenerator[RAGStreamChunk, None]:
        """
        Process a RAG query with streaming response
        
        Args:
            workspace_id: Workspace identifier
            query: User query
            session_id: Optional session ID for continuity
            top_k: Number of chunks to retrieve
        
        Yields:
            RAGStreamChunk objects for streaming response
        """
        try:
            # Send start chunk
            yield RAGStreamChunk(
                type="start",
                content="Starting query processing...",
                sources=None,
                metadata={"workspace_id": workspace_id, "query": query[:100]}
            )
            
            # Get or create session
            session = await self._get_or_create_session(workspace_id, session_id)
            
            # Step 1: Vector search
            yield RAGStreamChunk(
                type="searching",
                content="Searching knowledge base...",
                metadata={"step": "vector_search"}
            )
            
            similar_chunks = await self.vector_service.search_similar_chunks_async(
                query=query,
                workspace_id=workspace_id,
                limit=top_k
            )
            
            # Step 2: Build context (never send empty context to LLM - use fallback)
            has_docs = bool(similar_chunks)
            if has_docs:
                context_text = self._build_context_with_citations(similar_chunks)
            else:
                context_text = support_context_service.get_generic_customer_service_context(workspace_id)
            sources = self._format_sources(similar_chunks)
            
            # Send sources chunk
            yield RAGStreamChunk(
                type="sources",
                sources=sources,
                metadata={"sources_count": len(sources)}
            )
            
            # Step 3: Generate response
            yield RAGStreamChunk(
                type="generating",
                content="Generating response...",
                metadata={"step": "llm_generation"}
            )
            
            gemini_response = await self.llm_provider.generate_response_async(
                user_message=query,
                context=context_text,
                sources=similar_chunks if has_docs else [],
                source_type="document" if has_docs else "generic"
            )
            
            # Send answer chunk
            yield RAGStreamChunk(
                type="answer",
                content=gemini_response["content"],
                sources=None,
                metadata={
                    "model_used": gemini_response.get("model_used", "gemini-pro"),
                    "confidence_score": gemini_response.get("confidence_score", "medium"),
                    "tokens_used": gemini_response.get("tokens_used")
                }
            )
            
            # Send end chunk
            yield RAGStreamChunk(
                type="end",
                content="Query processing complete",
                sources=None,
                metadata={
                    "session_id": session.session_id,
                    "sources_count": len(sources)
                }
            )
            
        except Exception as e:
            logger.error(
                "RAG streaming query failed",
                error=str(e),
                workspace_id=workspace_id,
                query=query[:100]
            )
            
            # Send error chunk
            yield RAGStreamChunk(
                type="error",
                content="I apologize, but I'm having trouble processing your request right now. Please try again later.",
                sources=None,
                metadata={"error": str(e)}
            )
    
    def _build_context_with_citations(self, similar_chunks: List[Dict[str, Any]]) -> str:
        """Build context text with proper chunk citations"""
        if not similar_chunks:
            return ""
        
        context_parts = []
        for i, chunk in enumerate(similar_chunks, 1):
            chunk_id = chunk.get("chunk_id", f"chunk_{i}")
            content = chunk.get("content", chunk.get("text", ""))
            metadata = chunk.get("metadata", {})
            
            # Build citation
            citation = f"[chunk_id:{chunk_id}]"
            if metadata.get("document_id"):
                citation += f" [doc:{metadata['document_id']}]"
            if metadata.get("section_title"):
                citation += f" [section:{metadata['section_title']}]"
            
            context_parts.append(f"{citation} {content}")
        
        return "\n\n".join(context_parts)
    
    def _build_rag_prompt(
        self, 
        query: str, 
        context: str, 
        sources: List[Dict[str, Any]],
        response_language: Optional[str] = None
    ) -> str:
        """Build enhanced RAG prompt with proper instructions"""
        prompt_parts = [
            "System: You are CustomerCareGPT, a helpful support AI. Only answer using the provided context.\n\n",
            
            "Context (with metadata):\n",
            context,
            "\n\n",
            
            f"User Query: \"{query}\"\n\n",
            
            "Instruction: Answer in a helpful, professional tone. If unsure, say \"I don't know\". ",
            "Always cite sources using chunk_ids in your response. ",
            "Format citations as [chunk_id:123] when referencing specific information.\n\n",
            
            "Response:"
        ]
        
        return "".join(prompt_parts)
    
    def _format_sources(self, similar_chunks: List[Dict[str, Any]]) -> List[RAGSource]:
        """Format sources for response"""
        sources = []
        
        for chunk in similar_chunks:
            metadata = chunk.get("metadata", {})
            sources.append(RAGSource(
                chunk_id=chunk.get("chunk_id", ""),
                document_id=str(metadata.get("document_id", "")),
                chunk_index=metadata.get("chunk_index", 0),
                text=chunk.get("content", chunk.get("text", ""))[:200] + "..." if len(chunk.get("content", chunk.get("text", ""))) > 200 else chunk.get("content", chunk.get("text", "")),
                similarity_score=chunk.get("similarity_score", chunk.get("score", 0.0))
            ))
        
        return sources
    
    async def _get_or_create_session(
        self, 
        workspace_id: str, 
        session_id: Optional[str] = None
    ) -> ChatSession:
        """Get existing session or create new one"""
        if session_id:
            session = self.db.query(ChatSession).filter(
                ChatSession.session_id == session_id,
                ChatSession.workspace_id == workspace_id
            ).first()
            
            if session:
                return session
        
        # Create new session
        new_session_id = str(uuid.uuid4())
        # For testing, we'll use a default user_id since workspace_id is a UUID
        session = ChatSession(
            workspace_id=workspace_id,
            user_id=1,  # Default user_id for testing
            session_id=new_session_id,
            is_active=True
        )
        
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session)
        
        logger.info(
            "New RAG session created",
            workspace_id=workspace_id,
            session_id=new_session_id
        )
        
        return session
    
    async def _save_interaction(
        self,
        session: ChatSession,
        query: str,
        answer: str,
        sources: List[RAGSource],
        response_time_ms: int,
        tokens_used: Optional[int] = None,
        model_used: str = "gemini-pro"
    ):
        """Save interaction to database"""
        try:
            # Save user message
            user_message = ChatMessage(
                session_id=session.id,
                role="user",
                content=query
            )
            self.db.add(user_message)
            
            # Save assistant response
            assistant_message = ChatMessage(
                session_id=session.id,
                role="assistant",
                content=answer,
                model_used=model_used,
                response_time_ms=response_time_ms,
                tokens_used=tokens_used,
                sources_used=[source.dict() for source in sources],
                confidence_score="high" if len(sources) > 0 else "low"
            )
            self.db.add(assistant_message)
            
            # Update session
            from datetime import datetime
            session.updated_at = datetime.now()
            
            self.db.commit()
            try:
                # Invalidate analytics cache for this user/workspace (use user_id relation if available)
                analytics_cache.invalidate_workspace_sync(str(session.user_id))
            except Exception:
                pass
            
            logger.info(
                "RAG interaction saved",
                session_id=session.session_id,
                response_time_ms=response_time_ms,
                sources_count=len(sources)
            )
            
        except Exception as e:
            logger.error(
                "Failed to save RAG interaction",
                error=str(e),
                session_id=session.session_id
            )
            self.db.rollback()
            raise
