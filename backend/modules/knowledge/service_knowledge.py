"""Service-only shared knowledge, independent of research data."""
import json, uuid
def init(conn):
 conn.executescript('''CREATE TABLE IF NOT EXISTS service_knowledge(id TEXT PRIMARY KEY,author_id INTEGER NOT NULL,title TEXT NOT NULL,body TEXT NOT NULL,category TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
 CREATE TABLE IF NOT EXISTS service_knowledge_categories(id TEXT PRIMARY KEY,name TEXT NOT NULL UNIQUE,deleted INTEGER NOT NULL DEFAULT 0);''')
def handle(app,user,method,path,data):
 if user['role']!='service':raise PermissionError('仅客服人员可访问客服知识库')
 with app.db() as conn:
  if method=='GET':
   items=[dict(r) for r in conn.execute('SELECT k.*,u.name AS author FROM service_knowledge k LEFT JOIN users u ON u.id=k.author_id ORDER BY k.updated_at DESC,k.rowid DESC')]
   return {'items':items,'categories':[dict(r) for r in conn.execute('SELECT * FROM service_knowledge_categories ORDER BY rowid')],'userId':user['id']}
  conn.execute('BEGIN IMMEDIATE')
  ident=str(data.get('id') or '')
  if path.endswith('/categories'):
   old=conn.execute('SELECT * FROM service_knowledge_categories WHERE id=?',(ident,)).fetchone() if ident else None
   if ident and (not old or old['deleted']):raise ValueError('分类不存在')
   name=str(data.get('name','')).strip()
   if data.get('delete'):
    if not old:raise ValueError('请选择分类')
    conn.execute('UPDATE service_knowledge_categories SET deleted=1 WHERE id=?',(ident,))
    result={'id':ident,'name':old['name'],'deleted':1}
   else:
    if not name or len(name)>40:raise ValueError('分类名称需为1至40字')
    if conn.execute('SELECT 1 FROM service_knowledge_categories WHERE name=? AND id!=?',(name,ident)).fetchone():raise ValueError('分类名称已存在')
    if old:conn.execute('UPDATE service_knowledge_categories SET name=? WHERE id=?',(name,ident))
    else:
     ident=uuid.uuid4().hex;conn.execute('INSERT INTO service_knowledge_categories VALUES(?,?,0)',(ident,name))
    result={'id':ident,'name':name,'deleted':0}
   app.master.audit(conn,'service_knowledge_categories',ident,user,dict(old) if old else {},result)
   return result
  old=conn.execute('SELECT * FROM service_knowledge WHERE id=?',(ident,)).fetchone() if ident else None
  if ident and not old:raise ValueError('知识不存在')
  if old and old['author_id']!=user['id']:raise PermissionError('只有作者可以修改或删除此知识')
  if data.get('delete'):
   if not old:raise ValueError('请选择知识')
   conn.execute('DELETE FROM service_knowledge WHERE id=?',(ident,));result={'deleted':True}
  else:
   title=str(data.get('title','')).strip();body=str(data.get('body','')).strip();category=str(data.get('category',''))
   if not title or len(title)>200 or not body or len(body)>1000:raise ValueError('请填写标题（最多200字）和正文（最多1000字）')
   cat=conn.execute('SELECT * FROM service_knowledge_categories WHERE id=?',(category,)).fetchone()
   if not cat or (cat['deleted'] and (not old or old['category']!=category)):raise ValueError('请选择有效分类')
   tm=app.now()
   if old:conn.execute('UPDATE service_knowledge SET title=?,body=?,category=?,updated_at=? WHERE id=?',(title,body,category,tm,ident))
   else:
    ident=uuid.uuid4().hex;conn.execute('INSERT INTO service_knowledge VALUES(?,?,?,?,?,?,?)',(ident,user['id'],title,body,category,tm,tm))
   result=dict(conn.execute('SELECT * FROM service_knowledge WHERE id=?',(ident,)).fetchone())
  app.master.audit(conn,'service_knowledge',ident,user,dict(old) if old else {},result)
  return result
