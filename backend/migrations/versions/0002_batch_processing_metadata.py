"""Add processing timer and transaction date range without changing old rows."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("import_batches", sa.Column("transaction_date_start", sa.Date(), nullable=True))
    op.add_column("import_batches", sa.Column("transaction_date_end", sa.Date(), nullable=True))
    op.add_column("import_batches", sa.Column("processing_seconds", sa.Float(), nullable=True))


def downgrade():
    op.drop_column("import_batches", "processing_seconds")
    op.drop_column("import_batches", "transaction_date_end")
    op.drop_column("import_batches", "transaction_date_start")
