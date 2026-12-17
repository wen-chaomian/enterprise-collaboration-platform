"""Align all imported generated IDs, including configuration audit history."""
from alembic import op
from core.postgres_sequences import align_sequences
revision = '20261109_05'
down_revision = '20261109_04'
branch_labels = None
depends_on = None


def upgrade():
    align_sequences(op.get_bind())


def downgrade():
    raise RuntimeError('Sequence alignment must not be reversed')
