"""Account-isolated contract schemas in the same PostgreSQL database.

Only a server-authenticated numeric user id selects a schema. SQLAlchemy applies
that schema to every business table, including nested selects and downloads.
Global AI settings / durable workflow rows deliberately remain platform-owned.
"""
from contextlib import contextmanager
from sqlalchemy import text
from .storage import metadata

PRIVATE = [t for t in metadata.sorted_tables if t.schema == 'contract_private']

def schema_name(base, uid):
    uid = int(uid)
    if uid <= 0: raise ValueError('无效账号')
    return ('contract_user_' if base == 'public' else base + '_cu_') + str(uid)

def provision(conn, uid, copy_existing=False):
    base = conn.execute(text('SELECT current_schema()')).scalar_one()
    name = schema_name(base, uid)
    quote = conn.dialect.identifier_preparer.quote
    conn.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'), {'key':'contract-account:'+name})
    if conn.execute(text('SELECT 1 FROM pg_namespace WHERE nspname=:n'), {'n':name}).scalar(): return name
    conn.execute(text('CREATE SCHEMA '+quote(name)))
    previous = conn.get_execution_options().get('schema_translate_map', {'contract_private':None})
    conn.execution_options(schema_translate_map={'contract_private':name})
    try:
        metadata.create_all(conn, tables=PRIVATE)
        from .cache_versions import install
        install(conn,name)
        if copy_existing:
            for table in PRIVATE:
                cols = ','.join(quote(c.name) for c in table.c)
                source = ','.join(str(int(uid)) if c.name in ('created_by','decided_by','user_id') else quote(c.name) for c in table.c)
                target = quote(name)+'.'+quote(table.name)
                conn.execute(text(f'INSERT INTO {target} ({cols}) SELECT {source} FROM {quote(base)}.{quote(table.name)}'))
                for c in table.c:
                    if c.primary_key and c.autoincrement is True:
                        conn.execute(text(f"SELECT setval(pg_get_serial_sequence(:table,:col),COALESCE(MAX({quote(c.name)}),1),MAX({quote(c.name)}) IS NOT NULL) FROM {target}"), {'table':target,'col':c.name})
            # Copied pending imports are not silently submitted to an AI provider.
            conn.execute(text(f"UPDATE {quote(name)}.contract_v2_import_tasks SET status='failed',error_msg='初始数据中的未完成任务，请手动重试' WHERE status='recognizing'"))
    finally:
        conn.execution_options(schema_translate_map=previous)
    return name

@contextmanager
def transaction(runtime, uid):
    uid=int(uid)
    with runtime.account_lock:
        name=runtime.account_schemas.get(uid)
        if name is None:
            with runtime.engine.begin() as conn:name=provision(conn,uid)
            runtime.account_schemas[uid]=name
    with runtime.engine.begin() as conn:
        conn.execution_options(schema_translate_map={'contract_private':name})
        yield conn
