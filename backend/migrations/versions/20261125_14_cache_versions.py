"""Track shared rule and private contract changes in their writing transaction."""
from alembic import op
from sqlalchemy import text
from modules.contracts.cache_versions import install

revision='20261125_14'
down_revision='20261118_13'
branch_labels=None
depends_on=None

def upgrade():
    conn=op.get_bind()
    base=conn.execute(text('SELECT current_schema()')).scalar_one()
    install(conn,base,shared=True)
    for schema in conn.execute(text("SELECT nspname FROM pg_namespace WHERE nspname ~ '^contract_user_[0-9]+$'")).scalars():
        install(conn,schema)

def downgrade():
    conn=op.get_bind()
    quote=conn.dialect.identifier_preparer.quote
    schemas=conn.execute(text("SELECT nspname FROM pg_namespace WHERE nspname=current_schema() OR nspname ~ '^contract_user_[0-9]+$'")).scalars().all()
    for name in schemas:
        for group in ('rules','business'):
            conn.exec_driver_sql(f'DROP FUNCTION IF EXISTS {quote(name)}.contract_bump_{group}() CASCADE')
        conn.exec_driver_sql(f'DROP TABLE IF EXISTS {quote(name)}.contract_cache_versions')

