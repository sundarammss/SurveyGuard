"""add_dataset_upload_tables

Revision ID: 45e818d91f21
Revises: 32d717c89bd6
Create Date: 2026-07-19 22:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '45e818d91f21'
down_revision: Union[str, Sequence[str], None] = '32d717c89bd6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema to add dataset upload tables and extend anonymization_runs."""
    # 1. Create uploaded_datasets
    op.create_table(
        'uploaded_datasets',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('filename', sa.String(length=255), nullable=False),
        sa.Column('uploaded_by', sa.Integer(), nullable=False),
        sa.Column('row_count', sa.Integer(), nullable=False),
        sa.Column('column_names', sa.JSON(), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False, server_default='pending_mapping'),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('purged_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )

    # 2. Create uploaded_dataset_rows
    op.create_table(
        'uploaded_dataset_rows',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('dataset_id', sa.Integer(), nullable=False),
        sa.Column('row_index', sa.Integer(), nullable=False),
        sa.Column('raw_data', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['dataset_id'], ['uploaded_datasets.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_uploaded_dataset_rows_dataset_id'), 'uploaded_dataset_rows', ['dataset_id'], unique=False)

    # 3. Create dataset_column_mappings
    op.create_table(
        'dataset_column_mappings',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('dataset_id', sa.Integer(), nullable=False),
        sa.Column('column_name', sa.String(length=255), nullable=False),
        sa.Column('role', sa.String(length=50), nullable=False),
        sa.ForeignKeyConstraint(['dataset_id'], ['uploaded_datasets.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_dataset_column_mappings_dataset_id'), 'dataset_column_mappings', ['dataset_id'], unique=False)

    # 4. Extend anonymization_runs
    op.add_column(
        'anonymization_runs',
        sa.Column('source_type', sa.String(length=50), nullable=False, server_default='survey_response')
    )
    op.add_column(
        'anonymization_runs',
        sa.Column('dataset_id', sa.Integer(), sa.ForeignKey('uploaded_datasets.id'), nullable=True)
    )
    op.alter_column('anonymization_runs', 'survey_id', existing_type=sa.Integer(), nullable=True)

    # 5. Extend anonymized_responses
    op.alter_column('anonymized_responses', 'original_response_id', existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column('anonymized_responses', 'original_response_id', existing_type=sa.Integer(), nullable=False)
    op.alter_column('anonymization_runs', 'survey_id', existing_type=sa.Integer(), nullable=False)
    op.drop_column('anonymization_runs', 'dataset_id')
    op.drop_column('anonymization_runs', 'source_type')
    op.drop_index(op.f('ix_dataset_column_mappings_dataset_id'), table_name='dataset_column_mappings')
    op.drop_table('dataset_column_mappings')
    op.drop_index(op.f('ix_uploaded_dataset_rows_dataset_id'), table_name='uploaded_dataset_rows')
    op.drop_table('uploaded_dataset_rows')
    op.drop_table('uploaded_datasets')
