"""Application-owned contract resources and a serial import executor."""
import os,threading,json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sqlalchemy import update
from .storage import engine_for,initialize,tables
from .files import Store,extract
from . import configuration,importing
class Runtime:
 def __init__(self,core):
  self.core=core
  self.account_lock=threading.Lock();self.account_schemas={}
  url=getattr(core,'DATABASE_URL','')
  self.engine=engine_for(url)
  root=Path(core.ROOT);self.store=Store(Path(os.environ.get('PLATFORM_CONTRACT_STORAGE',str(root/'data/contract-storage'))));self.fonts=root/'backend/modules/contracts/assets/fonts';self.node_modules=root/'frontend/workspace-ui/node_modules';self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='contract-import');self.pending=set();self.lock=threading.Lock()
  from .graph import Workflows
  self.workflows=Workflows(self)
 def account(self,uid):
  from .accounts import transaction
  return transaction(self,uid)
 def resume(self):
  from .service import rows
  from .api import authorize
  with self.core.db() as conn:users=[dict(r) for r in conn.execute("SELECT * FROM users WHERE role='service' AND enabled=1 AND approved=1")]
  for ident in self.workflows.pending():self.executor.submit(self.recover,ident)
  for user in users:
   try:authorize(user)
   except Exception:continue
   with self.account(user['id']) as conn:ids=[r['id'] for r in rows(conn,'ImportTask',tables['ImportTask'].c.status=='recognizing')]
   for id in ids:self.submit(id,user['id'])
 def recover(self,ident):
  try:self.workflows.execute(ident)
  except Exception:pass  # persisted safe error; leave retryable, no silent success
 def submit(self,id,uid):
  with self.lock:
   if (uid,id) in self.pending:return
   self.pending.add((uid,id))
  self.executor.submit(self.process,id,uid)
 def process(self,id,uid):
  from .service import get
  try:
   with self.account(uid) as conn:task=get(conn,'ImportTask',id)
   if task['status']=='recognizing':self.workflows.invoke_import(id,uid)
  except Exception:
   with self.account(uid) as conn:conn.execute(update(tables['ImportTask']).where(tables['ImportTask'].c.id==id,tables['ImportTask'].c.status=='recognizing').values(status='failed',errorMsg='AI 暂时无法识别,可重试,或手动填写'))
  finally:
   with self.lock:self.pending.discard((uid,id))
 def process_once(self,id,operation,uid):
  from .service import get
  from .graph import record_result
  with self.account(uid) as conn:
   task=get(conn,'ImportTask',id)
   if task['status']=='recognizing':
    file=get(conn,'ContractFile',task['fileId'])
    ex=extract(self.store.read(conn,file['storagePath']),file['fileName']);importing.recognize(conn,id,configuration.provider(conn,self.store.root),ex)
   result={'taskId':id,'status':get(conn,'ImportTask',id)['status']}
   record_result(conn,operation,result)
   return result
 def close(self):self.executor.shutdown(wait=True,cancel_futures=True);self.engine.dispose()
