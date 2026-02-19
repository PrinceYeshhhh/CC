"""Referrals table and user.referral_code for GTM growth loop

Revision ID: 012_referrals
Revises: 011_learning_signals
Create Date: 2025-02-17

"""
from alembic import op
import sqlalchemy as sa

revision = "012_referrals"
down_revision = "011_learning_signals"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("referral_code", sa.String(32), nullable=True))
    op.create_index("ix_users_referral_code", "users", ["referral_code"], unique=True)

    op.create_table(
        "referrals",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("referrer_id", sa.Integer(), nullable=False),
        sa.Column("referred_email", sa.String(255), nullable=False),
        sa.Column("referral_code", sa.String(32), nullable=False),
        sa.Column("bonus_applied", sa.Boolean(), nullable=True, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["referrer_id"], ["users.id"]),
    )
    op.create_index("ix_referrals_referrer_id", "referrals", ["referrer_id"], unique=False)
    op.create_index("ix_referrals_referred_email", "referrals", ["referred_email"], unique=False)
    op.create_index("ix_referrals_referral_code", "referrals", ["referral_code"], unique=False)


def downgrade():
    op.drop_index("ix_referrals_referral_code", table_name="referrals")
    op.drop_index("ix_referrals_referred_email", table_name="referrals")
    op.drop_index("ix_referrals_referrer_id", table_name="referrals")
    op.drop_table("referrals")
    op.drop_index("ix_users_referral_code", table_name="users")
    op.drop_column("users", "referral_code")
