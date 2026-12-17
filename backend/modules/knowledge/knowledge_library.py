"""Endpoint-scoped knowledge with explicit cross-workspace visibility."""
import json, uuid
from modules.repair import repair_modules, service_modules
from modules.research import research_workspace
SCOPES={'service':'客服','repair':'维修','finance':'财务','cashier':'出纳','purchase':'采购','research':'研发','tax':'财税'}
# Roles without their own knowledge entry in a module-permission list.
FLAG_ROLES = frozenset(('finance','cashier','purchase','tax','boss'))

def assigned(user):
 role=user['role']
 if role=='service':return 'knowledge' in service_modules.assigned(user)
 if role=='repair':return 'knowledge' in repair_modules.assigned(user)
 if role=='research':return 'knowledge' in research_workspace.assigned(user)
 return role in FLAG_ROLES and bool(dict(user).get('knowledge_enabled',0))

def require_access(user):
 if not assigned(user):raise PermissionError('管理员未分配知识库模块')

def init(conn):
 conn.executescript("""CREATE TABLE IF NOT EXISTS shared_knowledge(id TEXT PRIMARY KEY,scope TEXT NOT NULL,author_id INTEGER NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,category TEXT NOT NULL,visibility TEXT NOT NULL DEFAULT 'internal',targets TEXT NOT NULL DEFAULT '[]',created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS knowledge_categories(id TEXT NOT NULL,scope TEXT NOT NULL,name TEXT NOT NULL,deleted INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(scope,id));
 CREATE TABLE IF NOT EXISTS knowledge_migrations(name TEXT PRIMARY KEY);""")
 for scope,table,cats in [('service','service_knowledge','service_knowledge_categories'),('research','research_knowledge','research_categories')]:
  if not conn.execute('SELECT 1 FROM knowledge_migrations WHERE name=?',(scope,)).fetchone():
   conn.execute('INSERT OR IGNORE INTO knowledge_categories SELECT id,?,name,deleted FROM '+cats,(scope,))
   for r in conn.execute('SELECT * FROM '+table).fetchall():
    conn.execute("INSERT OR IGNORE INTO shared_knowledge VALUES(?,?,?,?,?,?,'internal','[]',?,?)",(scope+'-'+r['id'],scope,r['author_id'],r['title'],r['body'],r['category'],r['created_at'],r['updated_at']))
   conn.execute('INSERT INTO knowledge_migrations VALUES(?)',(scope,))
def handle(app,user,method,path,data):
 scope=user['role']
 require_access(user)
 with app.db() as conn:
  if method=='GET':
   items=[]
   for r in conn.execute('SELECT k.*,u.name AS author,c.name AS category_name FROM shared_knowledge k LEFT JOIN users u ON u.id=k.author_id LEFT JOIN knowledge_categories c ON c.scope=k.scope AND c.id=k.category ORDER BY k.updated_at DESC,k.rowid DESC'):
    r=dict(r);r['targets']=json.loads(r['targets'])
    if scope=='boss' or r['scope']==scope or r['visibility']=='all' or (r['visibility']=='specified' and scope in r['targets']):items.append(r)
   return {'items':items,'categories':[dict(r) for r in conn.execute('SELECT * FROM knowledge_categories WHERE scope=? ORDER BY rowid',(scope,))],'scope':scope,'userId':user['id'],'readOnly':scope=='boss','sources':SCOPES}
  if scope=='boss':raise PermissionError('Boss知识库仅支持查看')
  conn.execute('BEGIN IMMEDIATE');ident=str(data.get('id') or '')
  if path.endswith('/categories'):
   old=conn.execute('SELECT * FROM knowledge_categories WHERE scope=? AND id=?',(scope,ident)).fetchone()
   if ident and (not old or old['deleted']):raise ValueError('分类不存在')
   name=str(data.get('name') or '').strip()
   if data.get('delete'):
    if not old:raise ValueError('请选择分类')
    conn.execute('UPDATE knowledge_categories SET deleted=1 WHERE scope=? AND id=?',(scope,ident));result={'id':ident,'deleted':1}
   else:
    if not name or len(name)>40:raise ValueError('分类名称需为1至40字')
    if conn.execute('SELECT 1 FROM knowledge_categories WHERE scope=? AND name=? AND id!=? AND deleted=0',(scope,name,ident)).fetchone():raise ValueError('分类已存在')
    if old:conn.execute('UPDATE knowledge_categories SET name=? WHERE scope=? AND id=?',(name,scope,ident))
    else:
     ident=uuid.uuid4().hex;conn.execute('INSERT INTO knowledge_categories VALUES(?,?,?,0)',(ident,scope,name))
    result={'id':ident,'name':name}
   app.master.audit(conn,'knowledge_categories',scope+':'+ident,user,dict(old) if old else {},result);return result
  old=conn.execute('SELECT * FROM shared_knowledge WHERE id=?',(ident,)).fetchone() if ident else None
  if ident and not old:raise ValueError('知识不存在')
  if old and (old['scope']!=scope or old['author_id']!=user['id']):raise PermissionError('只有本端作者可修改或删除知识')
  if data.get('delete'):
   if not old:raise ValueError('请选择知识')
   conn.execute('DELETE FROM shared_knowledge WHERE id=?',(ident,));result={'deleted':True}
  else:
   title=str(data.get('title') or '').strip();body=str(data.get('body') or '').strip();category=str(data.get('category') or '')
   if not title or len(title)>200 or not body or len(body)>1000:raise ValueError('请填写标题（最多200字）和正文（最多1000字）')
   cat=conn.execute('SELECT * FROM knowledge_categories WHERE scope=? AND id=?',(scope,category)).fetchone()
   if not cat or (cat['deleted'] and (not old or old['category']!=category)):raise ValueError('请选择有效分类')
   visibility=data.get('visibility','internal');targets=data.get('targets',[])
   if visibility not in ('internal','all','specified') or not isinstance(targets,list) or any(t not in SCOPES for t in targets):raise ValueError('共享范围无效')
   targets=sorted(set(targets)-{scope}) if visibility=='specified' else []
   if visibility=='specified' and not targets:raise ValueError('请选择至少一个共享端')
   tm=app.now();ident=ident or uuid.uuid4().hex
   conn.execute('INSERT INTO shared_knowledge VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET scope=excluded.scope,author_id=excluded.author_id,title=excluded.title,body=excluded.body,category=excluded.category,visibility=excluded.visibility,targets=excluded.targets,updated_at=excluded.updated_at',(ident,scope,user['id'],title,body,category,visibility,json.dumps(targets),old['created_at'] if old else tm,tm))
   result=dict(conn.execute('SELECT * FROM shared_knowledge WHERE id=?',(ident,)).fetchone())
  app.master.audit(conn,'shared_knowledge',ident,user,dict(old) if old else {},result);return result

def legacy(app,user,method,path,data,scope):
 if user['role']!=scope:raise PermissionError('无权访问其他端知识库')
 data=dict(data)
 if data.get('id') and not path.endswith('/categories'):
  with app.db() as conn:
   if not conn.execute('SELECT 1 FROM shared_knowledge WHERE id=?',(data['id'],)).fetchone():data['id']=scope+'-'+str(data['id'])
 result=handle(app,user,method,path,data)
 if method=='GET':result['items']=[r for r in result['items'] if r['scope']==scope]
 return result
