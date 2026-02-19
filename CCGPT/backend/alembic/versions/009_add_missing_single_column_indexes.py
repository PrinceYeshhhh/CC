"""Add missing single-column indexes for filter/order patterns

Revision ID: 009_add_missing_indexes
Revises: 008_add_performance_indexes
Create Date: 2025-02-17

Indexes for: user_id, document_id/file_id, chat_id/session_id, created_at,
and FK columns used in WHERE/ORDER to avoid full table scans.
"""
from alembic import op
import sqlalchemy as sa

revision = '009_add_missing_indexes'
down_revision = '008_add_performance_indexes'
branch_labels = None
depends_on = None


def upgrade():
    # Single-column indexes for common filter/order patterns (if not already covered by composite)
    indexes = [
        ('documents', 'uploaded_by', 'idx_documents_uploaded_by'),  # FK + list-by-user
        ('documents', 'uploaded_at', 'idx_documents_uploaded_at'),  # ORDER BY uploaded_at
        ('chat_sessions', 'user_id', 'idx_chat_sessions_user_id'),   # FK + list-by-user
        ('chat_sessions', 'created_at', 'idx_chat_sessions_created_at'),
        ('chat_messages', 'session_id', 'idx_chat_messages_session_id'),  # FK
        ('chat_messages', 'created_at', 'idx_chat_messages_created_at'),
        ('document_chunks', 'document_id', 'idx_document_chunks_document_id'),  # FK (may exist)
        ('document_chunks', 'created_at', 'idx_document_chunks_created_at'),
        ('embed_codes', 'user_id', 'idx_embed_codes_user_id'),       # FK
        ('embed_codes', 'created_at', 'idx_embed_codes_created_at'),
        ('users', 'workspace_id', 'idx_users_workspace_id'),         # FK (may exist from init)
        ('users', 'created_at', 'idx_users_created_at'),
    ]
    for table, column, name in indexes:
        try:
            op.create_index(name, table, [column], unique=False)
        except Exception:
            pass


def downgrade():
    indexes = [
        ('users', 'idx_users_created_at'),
        ('users', 'idx_users_workspace_id'),
        ('embed_codes', 'idx_embed_codes_created_at'),
        ('embed_codes', 'idx_embed_codes_user_id'),
        ('document_chunks', 'idx_document_chunks_created_at'),
        ('document_chunks', 'idx_document_chunks_document_id'),
        ('chat_messages', 'idx_chat_messages_created_at'),
        ('chat_messages', 'idx_chat_messages_session_id'),
        ('chat_sessions', 'idx_chat_sessions_created_at'),
        ('chat_sessions', 'idx_chat_sessions_user_id'),
        ('documents', 'idx_documents_uploaded_at'),
        ('documents', 'idx_documents_uploaded_by'),
    ]
    for table, name in indexes:
        try:
            op.drop_index(name, table_name=table)
        except Exception:
            pass
