"""Add durable synthetic survey runs and responses.

Revision ID: b6a4d2e8f013
Revises: a5f3c1d2e894
"""
from alembic import op

from app.models.synthetic import SyntheticResponse, SyntheticRun

revision = "b6a4d2e8f013"
down_revision = "a5f3c1d2e894"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    SyntheticRun.__table__.create(bind, checkfirst=True)
    SyntheticResponse.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    SyntheticResponse.__table__.drop(bind, checkfirst=True)
    SyntheticRun.__table__.drop(bind, checkfirst=True)
