"""LangGraph PostgreSQL checkpoints and contract human-confirmation queue.
DDL frozen from langgraph-checkpoint-postgres 3.2.0; indexes run transactionally.
"""
from alembic import op
revision='20261113_07'
down_revision='20261113_06'
branch_labels=None
depends_on=None
MIGRATIONS=['CREATE TABLE IF NOT EXISTS checkpoint_migrations (\n    v INTEGER PRIMARY KEY\n);', "CREATE TABLE IF NOT EXISTS checkpoints (\n    thread_id TEXT NOT NULL,\n    checkpoint_ns TEXT NOT NULL DEFAULT '',\n    checkpoint_id TEXT NOT NULL,\n    parent_checkpoint_id TEXT,\n    type TEXT,\n    checkpoint JSONB NOT NULL,\n    metadata JSONB NOT NULL DEFAULT '{}',\n    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)\n);", "CREATE TABLE IF NOT EXISTS checkpoint_blobs (\n    thread_id TEXT NOT NULL,\n    checkpoint_ns TEXT NOT NULL DEFAULT '',\n    channel TEXT NOT NULL,\n    version TEXT NOT NULL,\n    type TEXT NOT NULL,\n    blob BYTEA,\n    PRIMARY KEY (thread_id, checkpoint_ns, channel, version)\n);", "CREATE TABLE IF NOT EXISTS checkpoint_writes (\n    thread_id TEXT NOT NULL,\n    checkpoint_ns TEXT NOT NULL DEFAULT '',\n    checkpoint_id TEXT NOT NULL,\n    task_id TEXT NOT NULL,\n    idx INTEGER NOT NULL,\n    channel TEXT NOT NULL,\n    type TEXT,\n    blob BYTEA NOT NULL,\n    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)\n);", 'ALTER TABLE checkpoint_blobs ALTER COLUMN blob DROP not null;', 'SELECT 1;', '\n    CREATE INDEX IF NOT EXISTS checkpoints_thread_id_idx ON checkpoints(thread_id);\n    ', '\n    CREATE INDEX IF NOT EXISTS checkpoint_blobs_thread_id_idx ON checkpoint_blobs(thread_id);\n    ', '\n    CREATE INDEX IF NOT EXISTS checkpoint_writes_thread_id_idx ON checkpoint_writes(thread_id);\n    ', "ALTER TABLE checkpoint_writes ADD COLUMN IF NOT EXISTS task_path TEXT NOT NULL DEFAULT '';"]

def upgrade():
    op.execute("ALTER TABLE contract_jobs ADD COLUMN IF NOT EXISTS workflow_version INTEGER NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE contract_jobs ADD COLUMN IF NOT EXISTS approval TEXT NOT NULL DEFAULT ''")
    for version,sql in enumerate(MIGRATIONS):
        op.execute(sql)
        op.execute(f"INSERT INTO checkpoint_migrations(v) VALUES({version}) ON CONFLICT(v) DO NOTHING")

def downgrade():raise RuntimeError('Restore a verified backup; pending graph states must not be dropped')
