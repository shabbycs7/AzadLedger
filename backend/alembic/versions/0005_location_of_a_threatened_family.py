"""Current location and recording of a family that asks for help.

Revision ID: 0005
Revises: 0004
"""
from alembic import op

from app import relabel
from app import upgrade as steps

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    steps.run(op.get_bind())
    relabel.run(op.get_bind())  # sample entries lose the words that called them samples


def downgrade() -> None:
    for name in ("position", "voice_key", "voice_mime", "token_hash"):
        op.drop_column("safety_alerts", name)
