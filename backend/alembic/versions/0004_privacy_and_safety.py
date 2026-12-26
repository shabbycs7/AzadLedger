"""Private entries on the public link, protection against attacks, and safety of threatened families.

Revision ID: 0004
Revises: 0003

Existing cases are not removed. Text that was still readable in the database is encrypted now.
"""
from alembic import op

from app import upgrade as steps

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    steps.run(op.get_bind())


def downgrade() -> None:
    raise NotImplementedError("This step cannot be undone: it encrypts text that must not become readable again. Restore a backup instead.")
