"""Supplier classification and non-destructive removal."""
from alembic import op
import sqlalchemy as sa
revision='20261109_04'
down_revision='20261105_03'
branch_labels=None
depends_on=None

def upgrade():
    for name in ('supplier_type', 'deleted_at'):
        if name in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('payment_suppliers')}:
            continue
        op.add_column('payment_suppliers', sa.Column(name, sa.Text(), nullable=False, server_default=''))

def downgrade():
    raise RuntimeError('Restore a verified backup instead of destructive downgrade')
