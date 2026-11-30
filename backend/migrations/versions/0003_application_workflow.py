"""Application previews, export receipts and source worksheet provenance."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('import_batches', sa.Column('legacy_import', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("transactions", sa.Column("source_sheet", sa.Text(), nullable=True))
    op.create_table("import_previews",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("owner_hash", sa.String(64), nullable=False),
        sa.Column("source_filename", sa.String(255), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("batch_id", sa.Integer(), sa.ForeignKey("import_batches.id"), nullable=True))
    op.create_index("ix_import_previews_owner_hash", "import_previews", ["owner_hash"])
    op.create_index("ix_import_previews_expires_at", "import_previews", ["expires_at"])
    op.create_table("export_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("export_type", sa.String(16), nullable=False),
        sa.Column("exported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("exported_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("sheet_count", sa.Integer(), nullable=False),
        sa.Column("date_start", sa.Date(), nullable=True),
        sa.Column("date_end", sa.Date(), nullable=True),
        sa.Column("filters", sa.JSON(), nullable=False))


def downgrade():
    op.drop_table("export_events")
    op.drop_index("ix_import_previews_expires_at", "import_previews")
    op.drop_index("ix_import_previews_owner_hash", "import_previews")
    op.drop_table("import_previews")
    op.drop_column("transactions", "source_sheet")
    op.drop_column('import_batches', 'legacy_import')
