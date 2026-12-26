"""District Vigilance Committees and what government offices answered.

Revision ID: 0006
Revises: 0005
"""
from alembic import op

from app import upgrade as steps

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    steps.run(op.get_bind())


def downgrade() -> None:
    op.drop_table("government_letters")
    op.drop_table("vigilance_committees")
