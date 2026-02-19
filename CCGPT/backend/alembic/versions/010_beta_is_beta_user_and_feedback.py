"""Beta: is_beta_user on users, feedback table

Revision ID: 010_beta_feedback
Revises: 009_add_missing_indexes
Create Date: 2025-02-17

"""
from alembic import op
import sqlalchemy as sa

revision = '010_beta_feedback'
down_revision = '009_add_missing_indexes'
branch_labels = None
depends_on = None


def upgrade():
    # Add is_beta_user to users (default False)
    try:
        op.add_column('users', sa.Column('is_beta_user', sa.Boolean(), nullable=True, server_default=sa.text("false")))
    except Exception:
        pass

    # Create feedback table
    op.create_table(
        'feedback',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('category', sa.String(64), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('related_chat_id', sa.String(36), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_feedback_user_id', 'feedback', ['user_id'], unique=False)
    op.create_index('ix_feedback_created_at', 'feedback', ['created_at'], unique=False)


def downgrade():
    op.drop_index('ix_feedback_created_at', table_name='feedback')
    op.drop_index('ix_feedback_user_id', table_name='feedback')
    op.drop_table('feedback')
    try:
        op.drop_column('users', 'is_beta_user')
    except Exception:
        pass
