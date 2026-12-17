"""Durable AI workflows. No send/archive action is ever replayed automatically.

Business results and the operation result commit together. A checkpoint replay
therefore cannot create a second review after a crash between commit/checkpoint.
Checkpoints use their own PostgreSQL schema, never the retired graph tables.
"""
import json,uuid,re
from contextlib import contextmanager
from typing import TypedDict
from sqlalchemy import select,update,text
from fastapi.encoders import jsonable_encoder
from psycopg import Connection,sql
from psycopg.rows import dict_row
from langgraph.graph import StateGraph,START,END
from langsmith import tracing_context
from langgraph.types import interrupt,Command
from langgraph.checkpoint.postgres import PostgresSaver
from .storage import workflows

class State(TypedDict,total=False):
 operation_id:str
 result:dict
 confirmation:dict

def schema_name(engine):
 with engine.connect() as c:name=c.execute(text('SELECT current_schema()')).scalar()
 return 'contract_graph' if name=='public' else name+'_graph'

@contextmanager
def connection(engine):
 args,kwargs=engine.dialect.create_connect_args(engine.url)
 kwargs.update(autocommit=True,prepare_threshold=0,row_factory=dict_row)
 with Connection.connect(*args,**kwargs) as conn:
  conn.execute(sql.SQL('SET search_path TO {}').format(sql.Identifier(schema_name(engine))))
  yield conn

def initialize_checkpoints(engine):
 # Explicit migration/test setup only, not on ordinary HTTP requests.
 with engine.begin() as c:c.execute(text('CREATE SCHEMA IF NOT EXISTS "'+schema_name(engine)+'"'))
 with connection(engine) as c:PostgresSaver(c).setup()

def eligible(method,path):
 path=path.strip('/')
 return method=='POST' and bool(re.fullmatch(r'(?:review/upload|rules/test|\d+/review|review/\d+/(?:revise|repeat))',path))

class Workflows:
 def __init__(self,runtime):self.rt=runtime
 def create(self,kind,payload,actor):
  ident=uuid.uuid4().hex
  with self.rt.engine.begin() as c:c.execute(workflows.insert().values(id=ident,kind=kind,actor_id=actor,payload=json.dumps(payload,ensure_ascii=False)))
  return ident
 def request(self,user,method,path,q,b,upload):
  payload=dict(method=method,path=path,q=q,b=b)
  if upload:
   name='workflow-'+uuid.uuid4().hex+'.bin';(self.rt.store.root/name).write_bytes(upload['data'])
   payload['upload']={'name':upload['name'],'stored':name}
  ident=self.create('request',payload,user['id'])
  return self.execute(ident)
 def invoke_import(self,id,actor):
  with self.rt.engine.connect() as c:
   existing=c.execute(select(workflows).where(workflows.c.actor_id==actor,workflows.c.kind=='import',workflows.c.payload==json.dumps({'task_id':id},ensure_ascii=False)).order_by(workflows.c.created_at.desc())).mappings().first()
  ident=existing['id'] if existing and existing['status'] in ('queued','running','failed') else self.create('import',{'task_id':id},actor)
  return self.execute(ident)
 def execute(self,ident,resume=None):
  with tracing_context(enabled=False),connection(self.rt.engine) as pg:
   # Session lock also serializes separate processes/workers for the same job.
   pg.execute('SELECT pg_advisory_lock(hashtextextended(%s,0))',('contract:'+ident,))
   try:
    saver=PostgresSaver(pg);builder=StateGraph(State)
    builder.add_node('execute',self.perform)
    builder.add_node('human_confirmation',self.confirmation)
    builder.add_edge(START,'execute');builder.add_edge('execute','human_confirmation');builder.add_edge('human_confirmation',END)
    graph=builder.compile(checkpointer=saver);config={'configurable':{'thread_id':ident}}
    with self.rt.engine.connect() as c:saved=c.execute(select(workflows.c.confirmation).where(workflows.c.id==ident)).scalar()
    if resume is None and saved:resume=json.loads(saved)
    snapshot=graph.get_state(config)
    if resume is not None and snapshot.next:
     result=graph.invoke(Command(resume=resume),config)
    elif not snapshot.values:result=graph.invoke({'operation_id':ident},config)
    elif snapshot.next and snapshot.next!=('human_confirmation',):result=graph.invoke(None,config)
    else:result=snapshot.values
    with self.rt.engine.begin() as c:
     row=c.execute(select(workflows).where(workflows.c.id==ident)).mappings().one()
     status='completed' if resume is not None or row['confirmation'] else 'waiting_confirmation'
     c.execute(update(workflows).where(workflows.c.id==ident).values(status=status,error=None))
    return result['result']
   except Exception:
    with self.rt.engine.begin() as c:
     saved=c.execute(select(workflows.c.result).where(workflows.c.id==ident)).scalar()
     c.execute(update(workflows).where(workflows.c.id==ident).values(status='running' if saved is not None else 'failed',error='流程待恢复' if saved is not None else 'AI 流程未完成，可重试'))
    # If only checkpoint persistence failed, return the already committed result.
    # The browser must not retry a successful business operation as a new job.
    if saved is not None:return json.loads(saved)
    raise
   finally:pg.execute('SELECT pg_advisory_unlock(hashtextextended(%s,0))',('contract:'+ident,))
 def perform(self,state):
  ident=state['operation_id']
  with self.rt.engine.begin() as c:
   row=dict(c.execute(select(workflows).where(workflows.c.id==ident)).mappings().one())
   if row['result'] is not None:return {'result':json.loads(row['result'])}
   c.execute(update(workflows).where(workflows.c.id==ident).values(status='running',error=None))
  with self.rt.core.db() as c:user=c.execute('SELECT * FROM users WHERE id=?',(row['actor_id'],)).fetchone()
  if not user or user['role']!='service' or not user['enabled'] or not user['approved']:raise PermissionError('账号已不可使用合同工作台')
  from .api import authorize
  authorize(dict(user))
  payload=json.loads(row['payload'])
  if row['kind']=='import':result=self.rt.process_once(payload['task_id'],ident,user['id'])
  else:
   from .api import run
   upload=payload.get('upload')
   if upload:upload={'name':upload['name'],'data':(self.rt.store.root/upload['stored']).read_bytes()}
   result=run(self.rt,dict(user),payload['method'],payload['path'],payload['q'],payload['b'],upload,_operation=ident)
  return {'result':jsonable_encoder(result)}
 def confirmation(self,state):
  with self.rt.engine.connect() as c:row=c.execute(select(workflows).where(workflows.c.id==state['operation_id'])).mappings().one()
  value=json.loads(row['confirmation']) if row['confirmation'] else interrupt({'kind':row['kind'],'result':state['result']})
  return {'confirmation':value}
 def confirm(self,kind,target,decision,actor):
  # Called only after the explicit human action commits its business transaction.
  with self.rt.engine.begin() as c:
   rows=c.execute(select(workflows).where(workflows.c.status=='waiting_confirmation',workflows.c.actor_id==actor)).mappings().all();ids=[]
   for row in rows:
    payload=json.loads(row['payload']);result=json.loads(row['result'] or '{}')
    matched=(kind=='import' and row['kind']=='import' and payload.get('task_id')==target) or (kind=='review' and row['kind']=='request' and (result.get('recordId')==target or payload.get('path','').strip('/')==f'review/{target}/revise'))
    if matched:
     c.execute(update(workflows).where(workflows.c.id==row['id']).values(confirmation=json.dumps(decision,ensure_ascii=False)));ids.append(row['id'])
  for ident in ids:
   try:self.execute(ident,resume=decision)
   except Exception:pass  # confirmation is committed; startup resumes safely
 def pending(self):
  with self.rt.engine.connect() as c:return [r[0] for r in c.execute(select(workflows.c.id).where((workflows.c.status.in_(['queued','running'])) | (workflows.c.confirmation.is_not(None) & (workflows.c.status!='completed'))))]

def record_result(conn,ident,result):
 if ident:conn.execute(update(workflows).where(workflows.c.id==ident).values(result=json.dumps(jsonable_encoder(result),ensure_ascii=False)))
