"""add_analytics_outbox

Transactional outbox tracking survey responses awaiting analytical
(Parquet) export. No FK constraints by design — responses are deleted
via ORM cascades and outbox orphans are reconciled by the exporter
retention sweep.

Revision ID: a5f3c1d2e894
Revises: 45e818d91f21
Create Date: 2026-10-24

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a5f3c1d2e894'
down_revision: Union[str, Sequence[str], None] = '45e818d91f21'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # This project also creates tables at startup via Base.metadata.create_all,
    # so the table (and its indexes) may already exist. Keep the migration
    # safe for both fresh databases and create_all-bootstrapped ones.
    bind = op.get_bind()
    if sa.inspect(bind).has_table('analytics_outbox'):
        return
    op.create_table('analytics_outbox',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('response_id', sa.Integer(), nullable=False),
    sa.Column('survey_id', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False, server_default='pending'),
    sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
    sa.Column('last_attempted_at', sa.DateTime(), nullable=True),
    sa.Column('error_message', sa.String(length=512), nullable=True),
    sa.Column('created_at', sa.DateTime(), nullable=True),
    sa.Column('processed_at', sa.DateTime(), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('response_id', name='uq_analytics_outbox_response')
    )
    op.create_index(op.f('ix_analytics_outbox_response_id'), 'analytics_outbox', ['response_id'], unique=True)
    op.create_index(op.f('ix_analytics_outbox_survey_id'), 'analytics_outbox', ['survey_id'], unique=False)
    op.create_index('ix_analytics_outbox_status', 'analytics_outbox', ['status', 'last_attempted_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_analytics_outbox_status', table_name='analytics_outbox')
    op.drop_index(op.f('ix_analytics_outbox_survey_id'), table_name='analytics_outbox')
    op.drop_index(op.f('ix_analytics_outbox_response_id'), table_name='analytics_outbox')
    op.drop_table('analytics_outbox')
