"""Add sign-in codes, guest-owned sessions, and incremental summaries.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-24
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sign_in_codes",
        sa.Column("phone", sa.Text(), nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("salt", sa.Text(), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("phone", name="pk_sign_in_codes"),
    )
    op.add_column("sessions", sa.Column("guest_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_index("ix_sessions_guest_id", "sessions", ["guest_id"])
    op.add_column(
        "sessions",
        sa.Column("summarized_messages", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("sessions", "summarized_messages")
    op.drop_index("ix_sessions_guest_id", table_name="sessions")
    op.drop_column("sessions", "guest_id")
    op.drop_table("sign_in_codes")
