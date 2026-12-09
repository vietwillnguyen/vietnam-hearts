"""add service_health, the last observed outcome of each external service

Confirmation emails and the AI judge both stopped working without anything on
the dashboard saying so, and applications quietly stopped being processed. Each
row records when a service last worked, when it last failed and why, written by
the real send or call and by the dashboard's on-demand checks.

Additive only: a new table that nothing older reads, so an instance still on the
previous release is unaffected during a rollout.

Revision ID: 3b7e1c9d4a62
Revises: 09213ade570c
Create Date: 2026-12-08 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "3b7e1c9d4a62"
down_revision: str | Sequence[str] | None = "09213ade570c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "service_health",
        sa.Column("service", sa.String(), primary_key=True),
        sa.Column("last_checked_at", sa.DateTime(), nullable=True),
        sa.Column("last_ok_at", sa.DateTime(), nullable=True),
        sa.Column("last_failure_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_source", sa.String(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("service_health")
