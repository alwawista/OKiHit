"""add telegram_claimed_at to orders

Revision ID: 0002_telegram_claimed_at
Revises: 0001_initial
Create Date: 2026-06-07

"""

from alembic import op
import sqlalchemy as sa

revision = "0002_telegram_claimed_at"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column("telegram_claim_token", sa.String(128), nullable=True),
    )
    op.add_column(
        "orders",
        sa.Column("telegram_claim_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "orders",
        sa.Column("telegram_claimed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_orders_telegram_claim_token",
        "orders",
        ["telegram_claim_token"],
    )


def downgrade() -> None:
    op.drop_index("ix_orders_telegram_claim_token", table_name="orders")
    op.drop_column("orders", "telegram_claimed_at")
    op.drop_column("orders", "telegram_claim_expires_at")
    op.drop_column("orders", "telegram_claim_token")
