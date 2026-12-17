"""Business date for finance payment applications, independent of submission time."""
from alembic import op

revision = '20261125_16'
down_revision = '20261125_15'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE payment_requests ADD COLUMN IF NOT EXISTS order_date TEXT NOT NULL DEFAULT ''")


def downgrade():
    raise RuntimeError('Restore a verified backup instead of removing payment order dates')
