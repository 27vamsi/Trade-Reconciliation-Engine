"""align intent_events schema with ORM model

Revision ID: 002
Revises: 001
Create Date: 2026-04-26
"""

from typing import Sequence, Union

from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Older databases may have intent_events without status.
    op.execute(
        """
        ALTER TABLE intent_events
        ADD COLUMN IF NOT EXISTS status TEXT
        """
    )
    op.execute(
        """
        UPDATE intent_events
        SET status = 'pending'
        WHERE status IS NULL
        """
    )
    op.execute(
        """
        ALTER TABLE intent_events
        ALTER COLUMN status SET DEFAULT 'pending'
        """
    )
    op.execute(
        """
        ALTER TABLE intent_events
        ALTER COLUMN status SET NOT NULL
        """
    )
    op.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_intent_status_timestamp
        ON intent_events (status, intent_timestamp)
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_intent_status_timestamp")
    op.execute("ALTER TABLE intent_events DROP COLUMN IF EXISTS status")
