"""Role-scoped job guides. Adding is independent of the edit grant."""
import json
import uuid
from modules.guides import guide_processes

SCOPES=('purchase','finance','service','repair','cashier','research','tax')
FIELDS={'duties':('name','content','schedule'),'contacts':('problem','description','contact')}

def init(conn):
 columns={r['name'] for r in conn.execute('PRAGMA table_info(users)')}
 if 'job_guide_enabled' not in columns:
  conn.execute('ALTER TABLE users ADD COLUMN job_guide_enabled INTEGER NOT NULL DEFAULT 0')
  conn.execute("UPDATE users SET job_guide_enabled=1 WHERE role IN ('purchase','finance')")
 if 'job_guide_edit' not in columns:conn.execute('ALTER TABLE users ADD COLUMN job_guide_edit INTEGER NOT NULL DEFAULT 0')
 conn.executescript('''
 CREATE TABLE IF NOT EXISTS job_guide_migrations(name TEXT PRIMARY KEY);
 CREATE TABLE IF NOT EXISTS job_guide_rows(id TEXT PRIMARY KEY,scope TEXT NOT NULL,kind TEXT NOT NULL,data TEXT NOT NULL,position INTEGER NOT NULL,updated_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS job_guide_scope ON job_guide_rows(scope,kind,position);
 CREATE TABLE IF NOT EXISTS job_guide_contacts(id TEXT PRIMARY KEY,scope TEXT NOT NULL,name TEXT NOT NULL,deleted INTEGER NOT NULL DEFAULT 0);
 CREATE UNIQUE INDEX IF NOT EXISTS job_guide_contact_name ON job_guide_contacts(scope,name) WHERE deleted=0;
 CREATE TABLE IF NOT EXISTS job_guide_versions(scope TEXT NOT NULL,kind TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(scope,kind));
 ''')
 if not conn.execute("SELECT 1 FROM job_guide_migrations WHERE name='internal-default'").fetchone():
  conn.execute("UPDATE users SET job_guide_enabled=1 WHERE role IN ('purchase','finance','repair','cashier','research')")
  conn.execute("UPDATE users SET job_guide_enabled=0,job_guide_edit=0 WHERE role='supplier'")
  conn.execute("INSERT INTO job_guide_migrations VALUES('internal-default')")

def public(r):return {**json.loads(r['data']),'id':r['id'],'updated_at':r['updated_at']}

def handle(app,user,method,path,data):
 with app.db() as conn:
  if method!='GET':conn.execute('BEGIN IMMEDIATE')
  user=conn.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone()
  if not user or not user['enabled'] or not user['approved']:raise PermissionError('请先登录')
  admin=user['role']=='admin';scope=data.get('scope') if admin else ('repair' if user['role']=='supplier' else user['role'])
  if user['role']=='supplier' or scope not in SCOPES or (not admin and not user['job_guide_enabled']):raise PermissionError('管理员未分配岗位工作指引模块')
  if not admin and data.get('scope',scope)!=scope:raise PermissionError('无权访问其他端的岗位工作指引')
  editable=admin or bool(user['job_guide_edit']);kind=data.get('kind','duties')
  if kind=='processes':return guide_processes.handle(app,conn,user,method,data,scope,editable)
  if kind not in FIELDS:raise ValueError('清单类型不正确')
  version=conn.execute('SELECT version FROM job_guide_versions WHERE scope=? AND kind=?',(scope,kind)).fetchone()
  version=version[0] if version else 0
  if method=='GET':return {'scope':scope,'canEdit':editable,'version':version,'items':[public(r) for r in conn.execute('SELECT * FROM job_guide_rows WHERE scope=? AND kind=? ORDER BY position,id',(scope,kind))],'options':[dict(r) for r in conn.execute('SELECT id,name,deleted FROM job_guide_contacts WHERE scope=? ORDER BY rowid',(scope,))]}
  if path.endswith('/contacts'):
   ident=data.get('id');old=conn.execute('SELECT * FROM job_guide_contacts WHERE id=? AND scope=?',(ident,scope)).fetchone() if ident else None
   if (ident or data.get('delete')) and not editable:raise PermissionError('未分配编辑权限，可以新增对接人')
   if ident and (not old or old['deleted']):raise ValueError('对接人不存在或已删除')
   if data.get('delete'):
    if not old:raise ValueError('请选择对接人')
    conn.execute('UPDATE job_guide_contacts SET deleted=1 WHERE id=?',(ident,));result={'deleted':True}
   else:
    name=str(data.get('name','')).strip()
    if not name or len(name)>100:raise ValueError('对接人名称需为1至100字')
    if conn.execute('SELECT 1 FROM job_guide_contacts WHERE scope=? AND name=? AND deleted=0 AND id<>?',(scope,name,ident or '')).fetchone():raise ValueError('对接人名称已存在')
    if old:conn.execute('UPDATE job_guide_contacts SET name=? WHERE id=?',(name,ident))
    else:
     ident=uuid.uuid4().hex;conn.execute('INSERT INTO job_guide_contacts(id,scope,name) VALUES(?,?,?)',(ident,scope,name))
    result={'id':ident,'name':name,'deleted':0}
   app.master.audit(conn,'job_guide_contacts',ident,user,dict(old) if old else {},{**result,'scope':scope});return result
  changes=data.get('changes');batch=changes is not None
  if batch:
   if not editable:raise PermissionError('未分配编辑权限，可以新增记录')
   if type(data.get('version')) is not int or data['version']!=version:raise ValueError('清单已被其他人更新，请保留当前输入并重新读取后修改')
   if not isinstance(changes,list) or len(changes)>2000 or any(not isinstance(x,dict) or not x.get('id') for x in changes) or len({x['id'] for x in changes})!=len(changes):raise ValueError('批量修改数据不正确')
  else:
   if data.get('id') or data.get('delete') or 'order' in data:raise ValueError('请通过编辑表格保存修改')
   changes=[data]
  results=[]
  for change in changes:
   ident=change.get('id');old=conn.execute('SELECT * FROM job_guide_rows WHERE id=? AND scope=? AND kind=?',(ident,scope,kind)).fetchone() if ident else None
   if ident and not old:raise ValueError('记录不存在')
   before=public(old) if old else {}
   if change.get('delete'):
    conn.execute('DELETE FROM job_guide_rows WHERE id=?',(ident,));result={'deleted':True}
   else:
    values={k:str(change.get(k,before.get(k,''))).strip() for k in FIELDS[kind]}
    if not values[FIELDS[kind][0]]:raise ValueError('请填写'+('事项名称' if kind=='duties' else '问题'))
    if any(len(v)>5000 for v in values.values()):raise ValueError('单个字段最多5000字')
    if kind=='contacts' and values['contact']:
     opt=conn.execute('SELECT * FROM job_guide_contacts WHERE scope=? AND id=?',(scope,values['contact'])).fetchone()
     if not opt or (opt['deleted'] and before.get('contact')!=values['contact']):raise ValueError('对接人选项不可用')
    if old:conn.execute('UPDATE job_guide_rows SET data=?,updated_at=? WHERE id=?',(json.dumps(values,ensure_ascii=False),app.now(),ident))
    else:
     ident=uuid.uuid4().hex;position=conn.execute('SELECT COALESCE(MAX(position),0)+1 FROM job_guide_rows WHERE scope=? AND kind=?',(scope,kind)).fetchone()[0]
     conn.execute('INSERT INTO job_guide_rows VALUES(?,?,?,?,?,?)',(ident,scope,kind,json.dumps(values,ensure_ascii=False),position,app.now()))
    result=public(conn.execute('SELECT * FROM job_guide_rows WHERE id=?',(ident,)).fetchone())
   app.master.audit(conn,'job_guides',ident,user,{**before,'scope':scope,'kind':kind},{**result,'scope':scope,'kind':kind});results.append(result)
  if 'order' in data:
   order=data['order'];ids=[r[0] for r in conn.execute('SELECT id FROM job_guide_rows WHERE scope=? AND kind=? ORDER BY position,id',(scope,kind))]
   if not isinstance(order,list) or any(not isinstance(x,str) for x in order) or len(order)!=len(ids) or set(order)!=set(ids):raise ValueError('行顺序已变化，请重新读取清单')
   for i,ident in enumerate(order):conn.execute('UPDATE job_guide_rows SET position=? WHERE id=?',(i,ident))
   if order!=ids:app.master.audit(conn,'job_guides',scope+':'+kind,user,{'order':ids},{'order':order})
  conn.execute('INSERT INTO job_guide_versions VALUES(?,?,1) ON CONFLICT(scope,kind) DO UPDATE SET version=job_guide_versions.version+1',(scope,kind))
  return {'saved':len(results),'items':results,'version':version+1}
