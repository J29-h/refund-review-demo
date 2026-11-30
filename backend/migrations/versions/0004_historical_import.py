"""Distinguish historical workbook imports from active source batches."""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('import_batches', sa.Column('historical_import', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('import_previews', sa.Column('import_kind', sa.String(32), nullable=False, server_default='source'))


def downgrade():
    op.drop_column('import_previews', 'import_kind')
    op.drop_column('import_batches', 'historical_import')
