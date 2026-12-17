"""Shared research projects and append-only progress, with atomic transitions."""
import uuid
from datetime import date
from modules.research import research_workspace

def init(conn):
 fresh=not conn.execute("SELECT 1 FROM sqlite_master WHERE name='research_projects'").fetchone()
 conn.executescript('''CREATE TABLE IF NOT EXISTS research_projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,kind TEXT NOT NULL,owner TEXT NOT NULL DEFAULT '',due TEXT NOT NULL DEFAULT '',description TEXT NOT NULL DEFAULT '',status TEXT NOT NULL DEFAULT 'pending',created_at TEXT NOT NULL,updated_at TEXT NOT NULL,completed_at TEXT NOT NULL DEFAULT '');
 CREATE TABLE IF NOT EXISTS research_project_progress(id TEXT PRIMARY KEY,project_id TEXT NOT NULL,title TEXT NOT NULL,content TEXT NOT NULL,created_at TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS research_project_owners(id TEXT PRIMARY KEY,name TEXT NOT NULL,deleted INTEGER NOT NULL DEFAULT 0);''')
 if fresh:
  import json
  for u in conn.execute("SELECT id,research_modules FROM users WHERE role='research' AND research_modules IS NOT NULL").fetchall():
   modules=json.loads(u['research_modules'])
   if modules and 'projects' not in modules:conn.execute('UPDATE users SET research_modules=? WHERE id=?',(json.dumps(modules+['projects']),u['id']))

def handle(app,user,method,path,data):
 research_workspace.require(user,'projects')
 with app.db() as conn:
  if method=='GET':
   items=[dict(r) for r in conn.execute('SELECT * FROM research_projects ORDER BY updated_at DESC,rowid DESC')]
   progress={}
   for row in conn.execute('SELECT * FROM research_project_progress ORDER BY created_at,rowid'):
    progress.setdefault(row['project_id'],[]).append(dict(row))
   for item in items:item['progress']=progress.get(item['id'],[])
   return {'items':items,'owners':[dict(r) for r in conn.execute('SELECT * FROM research_project_owners ORDER BY rowid')]}
  conn.execute('BEGIN IMMEDIATE')
  ident=str(data.get('id') or '');tm=app.now()
  if path.endswith('/owners'):
   old=conn.execute('SELECT * FROM research_project_owners WHERE id=?',(ident,)).fetchone()
   if ident and (not old or old['deleted']):raise ValueError('负责人选项不存在')
   name=str(data.get('name','')).strip()
   if data.get('delete'):
    if not old:raise ValueError('请选择负责人')
    conn.execute('UPDATE research_project_owners SET deleted=1 WHERE id=?',(ident,))
   else:
    if not name or len(name)>40:raise ValueError('负责人名称需为1至40字')
    if conn.execute('SELECT 1 FROM research_project_owners WHERE name=? AND deleted=0 AND id!=?',(name,ident)).fetchone():raise ValueError('负责人已存在')
    if old:conn.execute('UPDATE research_project_owners SET name=? WHERE id=?',(name,ident))
    else:
     ident=uuid.uuid4().hex;conn.execute('INSERT INTO research_project_owners VALUES(?,?,0)',(ident,name))
   result=dict(conn.execute('SELECT * FROM research_project_owners WHERE id=?',(ident,)).fetchone())
   app.master.audit(conn,'research_project_owners',ident,user,dict(old) if old else {},result)
   return result
  old=conn.execute('SELECT * FROM research_projects WHERE id=?',(ident,)).fetchone() if ident else None
  if ident and not old:raise ValueError('事项不存在')
  action=data.get('action','save')
  if action not in ('save','progress','complete'):raise ValueError('操作不正确')
  if action=='complete':
   if not old or old['status']!='active':raise ValueError('只有进行中的事项可以完结')
   conn.execute("UPDATE research_projects SET status='completed',completed_at=?,updated_at=? WHERE id=?",(tm,tm,ident))
  else:
   if action=='progress' and (not old or old['status']=='completed'):raise ValueError('该事项不能添加进展')
   fields={k:str(data.get(k,old[k] if old else '') or '').strip() for k in ('name','kind','owner','due','description')}
   if not fields['name'] or len(fields['name'])>200:raise ValueError('请填写事项名称（最多200字）')
   if fields['kind'] not in ('product','problem'):raise ValueError('请选择跟进类型')
   if len(fields['description'])>5000:raise ValueError('说明最多5000字')
   owner=conn.execute('SELECT * FROM research_project_owners WHERE id=?',(fields['owner'],)).fetchone()
   if fields['owner'] and (not owner or (owner['deleted'] and (not old or old['owner']!=fields['owner']))):raise ValueError('请选择有效负责人')
   if fields['due']:
    try:date.fromisoformat(fields['due'])
    except ValueError:raise ValueError('计划完成时间不正确')
   if (action=='progress' or (old and old['status']!='pending')) and (not fields['owner'] or not fields['due']):raise ValueError('请补齐负责人和计划完成时间')
   if action=='progress':
    title=str(data.get('title','')).strip();content=str(data.get('content','')).strip()
    if not title or len(title)>200 or not content or len(content)>5000:raise ValueError('请填写进展标题（最多200字）和内容（最多5000字）')
    conn.execute('INSERT INTO research_project_progress VALUES(?,?,?,?,?)',(uuid.uuid4().hex,ident,title,content,tm))
   if old:
    status='active' if action=='progress' else old['status']
    conn.execute('UPDATE research_projects SET name=?,kind=?,owner=?,due=?,description=?,status=?,updated_at=? WHERE id=?',(*fields.values(),status,tm,ident))
   else:
    ident=uuid.uuid4().hex
    conn.execute('INSERT INTO research_projects(id,name,kind,owner,due,description,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)',(ident,*fields.values(),tm,tm))
  result=dict(conn.execute('SELECT * FROM research_projects WHERE id=?',(ident,)).fetchone())
  app.master.audit(conn,'research_projects',ident,user,dict(old) if old else {},{**result,**({'progress_title':title,'progress_content':content} if action=='progress' else {})})
  return result
