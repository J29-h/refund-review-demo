"""Persist incremental import policy and source-versus-inserted row counts."""
from alembic import op
import sqlalchemy as sa

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    # Additive only: no table rebuild, deletion, or change to existing transaction data.
    op.add_column('import_batches', sa.Column('only_new_rows', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('import_batches', sa.Column('skipped_rows', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('import_batches', sa.Column('skipped_priority_rows', sa.Integer(), nullable=False, server_default='0'))
    # Existing pending previews retain the append behavior they originally showed.
    op.add_column('import_previews', sa.Column('only_new_rows', sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column('import_previews', 'only_new_rows')
    op.drop_column('import_batches', 'skipped_priority_rows')
    op.drop_column('import_batches', 'skipped_rows')
    op.drop_column('import_batches', 'only_new_rows')
