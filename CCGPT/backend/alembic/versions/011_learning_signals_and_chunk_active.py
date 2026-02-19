"""Learning signals table, document_chunks.is_active for versioned KB

Revision ID: 011_learning_signals
Revises: 010_beta_feedback
Create Date: 2025-02-17

"""
from alembic import op
import sqlalchemy as sa

revision = "011_learning_signals"
down_revision = "010_beta_feedback"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "learning_signals",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("workspace_id", sa.String(36), nullable=False),
        sa.Column("signal_type", sa.String(64), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("similarity_score", sa.Float(), nullable=True),
        sa.Column("knowledge_gap", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_learning_signals_workspace_id", "learning_signals", ["workspace_id"], unique=False)
    op.create_index("ix_learning_signals_signal_type", "learning_signals", ["signal_type"], unique=False)
    op.create_index("ix_learning_signals_created_at", "learning_signals", ["created_at"], unique=False)
    op.create_index("ix_learning_signals_knowledge_gap", "learning_signals", ["knowledge_gap"], unique=False)

    try:
        op.add_column("document_chunks", sa.Column("is_active", sa.Boolean(), nullable=True, server_default=sa.text("true")))
    except Exception:
        pass


def downgrade():
    try:
        op.drop_column("document_chunks", "is_active")
    except Exception:
        pass
    op.drop_index("ix_learning_signals_knowledge_gap", table_name="learning_signals")
    op.drop_index("ix_learning_signals_created_at", table_name="learning_signals")
    op.drop_index("ix_learning_signals_signal_type", table_name="learning_signals")
    op.drop_index("ix_learning_signals_workspace_id", table_name="learning_signals")
    op.drop_table("learning_signals")
