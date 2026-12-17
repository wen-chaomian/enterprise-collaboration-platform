"""Original relational contract schema, namespaced inside the platform database.

Authentication is platform-owned. Private tables are translated to the authenticated
account schema; AI settings and workflow bookkeeping stay in the platform schema.
"""
import json
from pathlib import Path
from datetime import datetime, timezone
from sqlalchemy import (MetaData, Table, Column, Integer, Float, Boolean, String,
                        Text, LargeBinary, DateTime, UniqueConstraint, ForeignKeyConstraint, Index, create_engine)

metadata = MetaData()
tables = {}
SPEC = json.loads(Path(__file__).with_name('model-spec.json').read_text())
TYPES = {'Int': Integer, 'Float': Float, 'Boolean': Boolean,
         'String': Text, 'DateTime': DateTime(timezone=True)}

def now():
    return datetime.now(timezone.utc)

for spec in SPEC:
    columns = []
    for f in spec['fields']:
        opts = dict(key=f['key'], primary_key=f['pk'], nullable=False if f['pk'] else f['nullable'], unique=f['unique'])
        if f['auto']: opts['autoincrement'] = True
        if f['default'] is not None:
            value = f['default']
            opts['default'] = now if value == 'now()' else json.loads(value)
        if f['key'] == 'updatedAt': opts.update(default=now, onupdate=now)
        columns.append(Column(f['column'], TYPES[f['type']], **opts))
    table = Table(spec['table'], metadata, *columns, schema=None if spec['name'] in ('ContractSettings','ReviewRule') else 'contract_private')
    for unique in spec['uniques']:
        table.append_constraint(UniqueConstraint(*[table.c[key] for key in unique]))
    for i, keys in enumerate(spec['indexes']):
        Index(spec['table']+'_idx_'+str(i), *[table.c[key] for key in keys])
    tables[spec['name']] = table

for spec in SPEC:
    for relation in spec.get('relations', []):
        table=tables[spec['name']]; target=tables[relation['target']]
        table.append_constraint(ForeignKeyConstraint(
            [table.c[relation['field']]], [target.c[relation['reference']]],
            ondelete={'Cascade':'CASCADE','SetNull':'SET NULL'}.get(relation['onDelete'],'RESTRICT')))

def engine_for(url):
    from sqlalchemy.engine import make_url
    if not url or make_url(url).get_backend_name()!='postgresql':
        raise ValueError('合同工作台需要 PostgreSQL 数据库')
    return create_engine(url, pool_pre_ping=True, execution_options={'schema_translate_map':{'contract_private':None}})

def initialize(engine):
    if engine.dialect.name!='postgresql':raise ValueError('合同工作台需要 PostgreSQL 数据库')
    engine.update_execution_options(schema_translate_map={'contract_private':None})
    metadata.create_all(engine)
    from .cache_versions import install
    from sqlalchemy import text
    with engine.begin() as conn:
        base=conn.execute(text('SELECT current_schema()')).scalar_one()
        install(conn,base,shared=True)
        install(conn,base)

# Durable execution bookkeeping; original business tables remain unchanged.
workflows = Table('contract_v2_workflows', metadata,
    Column('id', Text, primary_key=True), Column('kind', Text, nullable=False),
    Column('actor_id', Integer, nullable=False), Column('payload', Text, nullable=False),
    Column('result', Text), Column('status', Text, nullable=False, default='queued'),
    Column('confirmation', Text), Column('error', Text),
    Column('created_at', DateTime(timezone=True), default=now, nullable=False),
    Column('updated_at', DateTime(timezone=True), default=now, onupdate=now, nullable=False))

assets = Table('contract_v2_assets', metadata,
    Column('path', Text, primary_key=True),
    Column('content', LargeBinary, nullable=False),
    Column('size', Integer, nullable=False),
    Column('sha256', Text, nullable=False),
    Column('mime', Text, nullable=False),
    schema='contract_private')
