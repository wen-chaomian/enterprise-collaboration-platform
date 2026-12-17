"""Transactional revisions for shared rules and private account projections."""
from sqlalchemy import text
from .storage import tables

def install(conn, schema, shared=False):
    quote=conn.dialect.identifier_preparer.quote
    s=quote(schema)
    group='rules' if shared else 'business'
    names=('ReviewRule','ContractSettings') if shared else ('Contract','Customer','ReviewRecord','ReviewDecision','ReviewIssue','ImportTask')
    rev=f'{s}.contract_cache_versions'
    conn.exec_driver_sql(f'CREATE TABLE IF NOT EXISTS {rev} (kind text PRIMARY KEY, revision uuid NOT NULL)')
    conn.execute(text(f'INSERT INTO {rev} VALUES(:kind,gen_random_uuid()) ON CONFLICT DO NOTHING'),{'kind':group})
    func=f'{s}.contract_bump_{group}'
    conn.exec_driver_sql(f"""CREATE OR REPLACE FUNCTION {func}() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN UPDATE {rev} SET revision=gen_random_uuid() WHERE kind='{group}'; RETURN NULL; END $$""")
    for name in names:
        table=f'{s}.{quote(tables[name].name)}'
        conn.exec_driver_sql(f'DROP TRIGGER IF EXISTS contract_cache_changed ON {table}')
        conn.exec_driver_sql(f'CREATE TRIGGER contract_cache_changed AFTER INSERT OR UPDATE OR DELETE OR TRUNCATE ON {table} FOR EACH STATEMENT EXECUTE FUNCTION {func}()')

def version(conn,shared=False):
    schema=None if shared else conn.get_execution_options().get('schema_translate_map',{}).get('contract_private')
    prefix=conn.dialect.identifier_preparer.quote(schema)+'.' if schema else ''
    kind='rules' if shared else 'business'
    return str(conn.execute(text(f'SELECT revision FROM {prefix}contract_cache_versions WHERE kind=:kind'),{'kind':kind}).scalar_one())

def current_rules(conn):
    from core.read_cache import configured,projection
    from .service import rows
    def load():
        return rows(conn,'ReviewRule',order=tables['ReviewRule'].c.sort)
    if not configured():return load()
    from fastapi.encoders import jsonable_encoder
    return projection(str(conn.engine.url),version(conn,True),'contract-rules',[],1800,lambda:jsonable_encoder(load()))


def import_status(conn,query):
    from sqlalchemy import select
    from .service import ApiError
    raw=query.get('ids','').split(',')
    if len(raw)>100 or any(not x.isdigit() or len(x)>12 for x in raw):raise ApiError('任务编号无效')
    t=tables['ImportTask']
    return {'items':[dict(r) for r in conn.execute(select(t.c.id,t.c.status).where(t.c.id.in_([int(x) for x in raw]))).mappings()]}


def read_page(rt,user,path,params,headers):
    from datetime import datetime
    import json,re
    from fastapi.encoders import jsonable_encoder
    from core import read_cache
    from . import dashboard,service
    from .api import names
    cache=read_cache.configured()
    with (rt.engine.begin() if path=='rules/sync' else rt.account(user['id'])) as conn:
        if path=='rules/sync':
            gen=version(conn,True)
            if cache:cache.call('expire',read_cache.projection_key(str(conn.engine.url),gen,'contract-rules',[]),1800)
            return {'revision':gen}
        with rt.core.db() as platform:
            users=platform.execute("SELECT revision FROM cache_revisions WHERE table_name='users'").fetchone()
        revision=read_cache.digest([version(conn),users[0] if users else '',datetime.now(service.BEIJING).date()])
        identity=read_cache.namespace(rt.core)
        view=headers.get('X-Platform-View','')
        lease=(identity+':contract-view:'+read_cache.digest([view,headers.get('Authorization'),user['id']])
               if cache and re.fullmatch(r'[a-zA-Z0-9_-]{12,96}',view) else None)
        if path=='sync':
            if lease:
                for value in (cache.call('hvals',lease) or []):
                    saved,key=json.loads(value)
                    if saved==revision:cache.call('expire',key,120)
                cache.call('expire',lease,240)
            return {'revision':revision}
        def load():
            if path=='dashboard':return dashboard.dashboard(conn,user)
            if path=='badges':return dashboard.badges(conn)
            result=service.list_contracts(conn,params,user)
            people=names(rt.core)
            for item in result['items']:item['createdByName']=people.get(item['createdBy'],'系统')
            return result
        args=[user['id'],params]
        result=read_cache.projection(identity,revision,'contract-'+path,args,120,lambda:jsonable_encoder(load()))
        if lease:
            key=read_cache.projection_key(identity,revision,'contract-'+path,args)
            cache.call('eval',read_cache.REGISTER,1,lease,path or 'list',json.dumps([revision,key]),240)
        return result
