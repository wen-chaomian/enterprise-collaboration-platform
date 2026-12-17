"""Import only the original demonstration fixture into an empty isolated store."""
import json
from datetime import datetime,timezone
from sqlalchemy import select,func,insert,text
from .storage import tables,SPEC

def load(conn,path,actor_id=None):
    if any(conn.execute(select(func.count()).select_from(t)).scalar_one() for t in tables.values()):
        raise ValueError('演示数据只能写入空合同库，禁止覆盖已有业务数据')
    fixture=json.loads(path.read_text())
    for spec in SPEC:
        for row in fixture[spec['name']]:
            values=dict(row)
            for field in spec['fields']:
                key=field['key'];v=values[key]
                if v is not None and field['type']=='DateTime':
                    values[key]=datetime.fromtimestamp(v/1000,timezone.utc) if isinstance(v,(int,float)) else datetime.fromisoformat(v.replace('Z','+00:00'))
                elif v is not None and field['type']=='Boolean':values[key]=bool(v)
            if actor_id is not None:
                for key in ('createdBy','userId','decidedBy'):
                    if key in values and values[key] is not None:values[key]=actor_id
            conn.execute(insert(tables[spec['name']]).values(**values))
    if conn.dialect.name=='postgresql':
        for spec in SPEC:
            for f in spec['fields']:
                if not f['auto']:continue
                schema=conn.get_execution_options().get('schema_translate_map',{}).get(tables[spec['name']].schema) if tables[spec['name']].schema else None
                table=((schema+'.') if schema else '')+spec['table'];column=f['column']
                conn.execute(text(f"SELECT setval(pg_get_serial_sequence('{table}', '{column}'), COALESCE((SELECT MAX({column}) FROM {table}),1), EXISTS(SELECT 1 FROM {table}))"))

    from .files import Store
    store=Store(path.parent/'storage')
    references=[]
    for model,key in [('CompanySeal','imagePath'),('ContractTemplateVersion','filePath'),('ContractFile','storagePath')]:
        references.extend(r[key] for r in fixture[model] if r.get(key))
    for name in set(references):store.put(conn,name,store.path(name).read_bytes())
