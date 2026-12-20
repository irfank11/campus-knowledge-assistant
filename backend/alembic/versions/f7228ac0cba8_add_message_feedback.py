
"""Create the complete database schema.

Revision ID: f7228ac0cba8
Revises: db66bd3eebcd
"""

from alembic import op
from app.db.base import Base

revision = "f7228ac0cba8"
down_revision = "db66bd3eebcd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())


