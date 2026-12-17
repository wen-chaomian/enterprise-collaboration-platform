"""Tax read-only order permissions and isolated contract execution checkpoints."""
from alembic import op
from sqlalchemy import text
from modules.contracts.storage import workflows
revision='20261116_09'
down_revision='20261113_08'
branch_labels=None
depends_on=None

def upgrade():
    op.execute('ALTER TABLE users ADD COLUMN IF NOT EXISTS tax_modules TEXT')
    workflows.create(op.get_bind(),checkfirst=True)
    from langgraph.checkpoint.postgres import PostgresSaver
    # Qualified separate schema; never reuse/drop retired public checkpoints.
    op.execute('CREATE SCHEMA IF NOT EXISTS contract_graph')
    for version,statement in enumerate(PostgresSaver.MIGRATIONS):
        statement=statement.replace('CONCURRENTLY ', '')
        import re
        statement=re.sub(r'(?<![\w.])(checkpoint_migrations|checkpoint_blobs|checkpoint_writes|checkpoints)(?!\w)',r'contract_graph.\1',statement)
        op.execute(statement)
        op.execute(text('INSERT INTO contract_graph.checkpoint_migrations(v) VALUES (:v) ON CONFLICT DO NOTHING').bindparams(v=version))

def downgrade():
    raise RuntimeError('Restore the verified backup; workflow states must be retained')
