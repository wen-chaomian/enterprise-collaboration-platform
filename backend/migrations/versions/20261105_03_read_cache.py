"""Transactional per-table cache stamps; no business data changes."""
from alembic import op
import sqlalchemy as sa
revision='20261105_03'
down_revision='20261104_02'
branch_labels=None
depends_on=None

def upgrade():
    op.execute('CREATE TABLE cache_revisions(table_name TEXT PRIMARY KEY, revision TEXT NOT NULL)')
    op.execute('''CREATE FUNCTION platform_cache_stamp() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN UPDATE cache_revisions SET revision=gen_random_uuid()::text WHERE table_name=TG_TABLE_NAME;
    RETURN NULL; END $$''')
    names=op.get_bind().execute(sa.text("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename NOT IN ('cache_revisions','alembic_version')")).scalars().all()
    for name in names:
        op.get_bind().execute(sa.text('INSERT INTO cache_revisions VALUES(:name,gen_random_uuid()::text)'),{'name':name})
        quoted=op.get_bind().dialect.identifier_preparer.quote(name)
        op.execute(f'CREATE TRIGGER platform_cache_stamp AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON {quoted} FOR EACH STATEMENT EXECUTE FUNCTION platform_cache_stamp()')

def downgrade():
    raise RuntimeError('Restore a verified backup instead of destructive downgrade')
