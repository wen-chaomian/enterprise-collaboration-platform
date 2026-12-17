"""Disable existing knowledge access once. Subsequent grants are explicit."""
import json

from alembic import op
import sqlalchemy as sa

revision = '20261125_17'
down_revision = '20261125_16'
branch_labels = None
depends_on = None


def upgrade():
    op.execute('ALTER TABLE users ADD COLUMN IF NOT EXISTS knowledge_enabled INTEGER NOT NULL DEFAULT 0')
    conn = op.get_bind()
    for column in ('service_modules', 'repair_modules', 'research_modules'):
        for row in conn.execute(sa.text(f'SELECT id, {column} FROM users WHERE {column} IS NOT NULL')).mappings().all():
            modules = json.loads(row[column])
            if 'knowledge' in modules:
                conn.execute(sa.text(f'UPDATE users SET {column}=:modules WHERE id=:id'),
                             dict(id=row['id'], modules=json.dumps([key for key in modules if key != 'knowledge'])))


def downgrade():
    raise RuntimeError('Restore a permission snapshot to recover previous grants')
