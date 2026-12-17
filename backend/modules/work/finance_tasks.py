from contextlib import nullcontext
"""Account-owned finance work checklist and account module permissions."""
import json,uuid
class AccessDenied(PermissionError):pass
DEFAULT_MODULES=('payments','units','repair_orders','return_orders','tasks','weekly')
MODULES=DEFAULT_MODULES+('offline_orders',)
TAX_MODULES=('repair_orders','offline_orders')
def tax_assigned(user):
 raw=dict(user).get('tax_modules')
 return list(TAX_MODULES) if raw is None else json.loads(raw)
FIELDS=('category','name','frequency','time_requirement','work_requirement','contact','reviewer')
CHOICES=('category','frequency','reviewer')
def assigned(user):
 raw=dict(user).get('finance_modules')
 return list(DEFAULT_MODULES) if raw is None else json.loads(raw)
def require(user,module):
 if not user or not user['enabled'] or not user['approved']:raise AccessDenied('账号不可用')
 if user['role']=='tax' and module!='weekly' and (module not in TAX_MODULES or module not in tax_assigned(user)):raise AccessDenied('管理员未分配此财税订单模块')
 if user['role']=='finance' and module not in assigned(user):raise AccessDenied('管理员未分配此财务模块')
def route_module(path,method,query=''):
 if path.startswith('/api/finance-weekly'):return 'weekly'
 if path.startswith('/api/finance-tasks'):return 'tasks'
 if path.startswith(('/api/payment-suppliers','/api/supplier-accounts','/api/company-entities')):return 'units'
 if path.startswith('/api/payment-requests'):return 'payments'
 if path=='/api/attachment' and 'payment_requests' in query:return 'payments'
 return None

def init(conn):
 if 'tax_modules' not in [r['name'] for r in conn.execute('PRAGMA table_info(users)')]:conn.execute('ALTER TABLE users ADD COLUMN tax_modules TEXT')
 if 'finance_modules' not in [r['name'] for r in conn.execute('PRAGMA table_info(users)')]:conn.execute('ALTER TABLE users ADD COLUMN finance_modules TEXT')
 conn.executescript('''CREATE TABLE IF NOT EXISTS finance_task_options(id TEXT PRIMARY KEY,owner_user_id INTEGER NOT NULL,kind TEXT NOT NULL,name TEXT NOT NULL,deleted INTEGER NOT NULL DEFAULT 0);
 CREATE UNIQUE INDEX IF NOT EXISTS finance_option_name ON finance_task_options(owner_user_id,kind,name) WHERE deleted=0;
 CREATE TABLE IF NOT EXISTS finance_tasks(id TEXT PRIMARY KEY,owner_user_id INTEGER NOT NULL,category TEXT NOT NULL DEFAULT '',name TEXT NOT NULL,frequency TEXT NOT NULL DEFAULT '',time_requirement TEXT NOT NULL DEFAULT '',work_requirement TEXT NOT NULL DEFAULT '',contact TEXT NOT NULL DEFAULT '',reviewer TEXT NOT NULL DEFAULT '');
 ''')
def public(conn,row):
 d=dict(row)
 for key in CHOICES:
  opt=conn.execute('SELECT name FROM finance_task_options WHERE id=?',(d[key],)).fetchone()
  d[key+'_name']=opt['name'] if opt else ''
 return d
def handle(app,user,method,path,data,_conn=None):
 if user['role']!='finance':raise PermissionError('仅财务账号可以使用工作事项清单')
 with (nullcontext(_conn) if _conn is not None else app.db()) as conn:
  fresh=conn.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone();require(fresh,'tasks')
  if method=='GET':
   return {'items':[public(conn,r) for r in conn.execute('SELECT * FROM finance_tasks WHERE owner_user_id=? ORDER BY rowid DESC',(user['id'],))], 'options':[dict(r) for r in conn.execute('SELECT * FROM finance_task_options WHERE owner_user_id=? ORDER BY rowid',(user['id'],))]}
  if _conn is None and 'changes' in data:
   changes=data['changes']
   if not isinstance(changes,list) or len(changes)>1000:raise ValueError('批量修改数据不正确')
   ids=[x.get('id') for x in changes if isinstance(x,dict)]
   if len(ids)!=len(changes) or not all(ids) or len(set(ids))!=len(ids):raise ValueError('批量修改记录不正确')
   conn.execute('BEGIN IMMEDIATE')
   for change in changes:handle(app,user,'POST','/api/finance-tasks',change,conn)
   return {'saved':len(changes)}
  if not conn.in_transaction:conn.execute('BEGIN IMMEDIATE')
  option=path=='/api/finance-tasks/options';table='finance_task_options' if option else 'finance_tasks'
  ident=data.get('id');old=conn.execute('SELECT * FROM '+table+' WHERE id=? AND owner_user_id=?',(ident,user['id'])).fetchone() if ident else None
  if ident and not old:raise ValueError('记录不存在，请刷新')
  if not option and data.get('delete') is True:
   if not old:raise ValueError('请选择要删除的事项')
   conn.execute('DELETE FROM finance_tasks WHERE id=? AND owner_user_id=?',(ident,user['id']))
   app.master.audit(conn,table,ident,user,dict(old),{})
   return {'id':ident,'deleted':True}
  if option:
   kind=data.get('kind');name=str(data.get('name','')).strip()
   if kind not in CHOICES or (old and old['kind']!=kind):raise ValueError('选项分类不正确')
   if not name or len(name)>100:raise ValueError('选项名称需为1至100字')
   if old and old['deleted']:raise ValueError('选项已删除')
   deleted=int(data.get('delete') is True)
   if not deleted and conn.execute('SELECT 1 FROM finance_task_options WHERE kind=? AND name=? AND deleted=0 AND id!=? AND owner_user_id=?',(kind,name,ident or '',user['id'])).fetchone():raise ValueError('同类选项名称已存在')
   values={'kind':kind,'name':name,'deleted':deleted}
  else:
   values={k:str(data.get(k,'')).strip() for k in FIELDS}
   if not values['name']:raise ValueError('请填写事项名称')
   if any(len(v)>5000 for v in values.values()):raise ValueError('单个字段最多5000字')
   for key in CHOICES:
    if not values[key]:continue
    selected=conn.execute('SELECT * FROM finance_task_options WHERE id=? AND kind=? AND owner_user_id=?',(values[key],key,user['id'])).fetchone()
    if not selected or (selected['deleted'] and (not old or old[key]!=values[key])):raise ValueError('所选选项已删除，请重新选择')
  if old:
   conn.execute('UPDATE '+table+' SET '+','.join(k+'=?' for k in values)+' WHERE id=?',(*values.values(),ident))
  else:
   ident=uuid.uuid4().hex;values['owner_user_id']=user['id'];conn.execute('INSERT INTO '+table+' (id,'+','.join(values)+') VALUES ('+','.join('?' for _ in range(len(values)+1))+')',(ident,*values.values()))
  result=dict(conn.execute('SELECT * FROM '+table+' WHERE id=?',(ident,)).fetchone())
  app.master.audit(conn,table,ident,user,dict(old) if old else {},result)
  return result
