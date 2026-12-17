"""Isolated contract workspace; additive tables, existing orders untouched."""
from alembic import op
SQL = "\nCREATE TABLE IF NOT EXISTS contract_records(id TEXT PRIMARY KEY,owner_id INTEGER NOT NULL,number TEXT NOT NULL UNIQUE,status TEXT NOT NULL DEFAULT 'draft',body TEXT NOT NULL DEFAULT '{}',revision INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);\nCREATE INDEX IF NOT EXISTS contract_owner ON contract_records(owner_id,updated_at);\nCREATE TABLE IF NOT EXISTS contract_customers(id TEXT PRIMARY KEY,owner_id INTEGER NOT NULL,body TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 1,updated_at TEXT NOT NULL);\nCREATE TABLE IF NOT EXISTS contract_options(id TEXT PRIMARY KEY,owner_id INTEGER NOT NULL,kind TEXT NOT NULL,name TEXT NOT NULL,UNIQUE(owner_id,kind,name));\nCREATE TABLE IF NOT EXISTS contract_files(id TEXT PRIMARY KEY,owner_id INTEGER NOT NULL,contract_id TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL,name TEXT NOT NULL,mime TEXT NOT NULL,content TEXT NOT NULL,sha256 TEXT NOT NULL,created_at TEXT NOT NULL);\nCREATE INDEX IF NOT EXISTS contract_file_owner ON contract_files(owner_id,contract_id);\nCREATE TABLE IF NOT EXISTS contract_jobs(id TEXT PRIMARY KEY,owner_id INTEGER NOT NULL,contract_id TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL,status TEXT NOT NULL,request TEXT NOT NULL,result TEXT NOT NULL DEFAULT '{}',error TEXT NOT NULL DEFAULT '',attempts INTEGER NOT NULL DEFAULT 0,lease TEXT NOT NULL DEFAULT '',runner TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL,updated_at TEXT NOT NULL);\nCREATE INDEX IF NOT EXISTS contract_job_queue ON contract_jobs(status,lease);\nCREATE TABLE IF NOT EXISTS contract_reviews(id TEXT PRIMARY KEY,owner_id INTEGER NOT NULL,contract_id TEXT NOT NULL DEFAULT '',job_id TEXT NOT NULL,body TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 1,created_at TEXT NOT NULL);\nCREATE TABLE IF NOT EXISTS contract_audit(id TEXT PRIMARY KEY,owner_id INTEGER NOT NULL,contract_id TEXT NOT NULL DEFAULT '',action TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL);\nCREATE TABLE IF NOT EXISTS contract_config(id TEXT PRIMARY KEY,kind TEXT NOT NULL,body TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 1,updated_at TEXT NOT NULL);\nCREATE TABLE IF NOT EXISTS contract_config_audit(id TEXT PRIMARY KEY,actor_id INTEGER NOT NULL,config_id TEXT NOT NULL,action TEXT NOT NULL,created_at TEXT NOT NULL);\n"
TABLES = ('contract_records', 'contract_customers', 'contract_options', 'contract_files', 'contract_jobs', 'contract_reviews', 'contract_audit', 'contract_config', 'contract_config_audit')
revision='20261113_06'
down_revision='20261109_05'
branch_labels=None
depends_on=None

def upgrade():
    for sql in SQL.split(';'):
        if sql.strip():op.execute(sql)
    for name in TABLES:
        op.execute("INSERT INTO cache_revisions VALUES('"+name+"',gen_random_uuid()::text) ON CONFLICT(table_name) DO NOTHING")
        op.execute(f'DROP TRIGGER IF EXISTS platform_cache_stamp ON {name}')
        op.execute(f'CREATE TRIGGER platform_cache_stamp AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON {name} FOR EACH STATEMENT EXECUTE FUNCTION platform_cache_stamp()')
def downgrade():raise RuntimeError('Restore a verified backup; contract data must not be dropped')
