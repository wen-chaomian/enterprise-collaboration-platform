"""Private account memos; image bytes never appear in shared endpoints."""
import base64
import io
import json
import uuid
from PIL import Image
ROLES=('service','finance','cashier','purchase','research','tax')
def init(conn):
 conn.execute('CREATE TABLE IF NOT EXISTS workspace_notes(id TEXT PRIMARY KEY,owner INTEGER NOT NULL,data TEXT NOT NULL,version INTEGER NOT NULL,updated_at TEXT NOT NULL)')
def public(row,full=True):
 d=json.loads(row['data'])
 if not full:d={'title':d['title'],'content':d['content'],'pinned':d['pinned'],'imageCount':len(d['images'])}
 return dict(d,id=row['id'],version=row['version'],updated_at=row['updated_at'])
def handle(app,user,method,data):
 with app.db() as c:
  if method!='GET':c.execute('BEGIN IMMEDIATE')
  u=c.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone()
  if not u or not u['enabled'] or not u['approved'] or u['role'] not in ROLES:raise PermissionError('无权访问备忘录')
  ident=data.get('id');old=c.execute('SELECT * FROM workspace_notes WHERE id=? AND owner=?',(ident,u['id'])).fetchone() if ident else None
  if ident and not old:raise PermissionError('备忘录不存在或无权访问')
  if method=='GET':return public(old) if old else {'items':[public(r,False) for r in c.execute('SELECT * FROM workspace_notes WHERE owner=? ORDER BY updated_at DESC,id DESC',(u['id'],))]}
  if old and data.get('version')!=old['version']:raise ValueError('此备忘录已在其他页面更新，当前输入已保留，请重新打开后修改')
  if data.get('delete'):
   if not old:raise ValueError('请选择备忘录')
   c.execute('DELETE FROM workspace_notes WHERE id=?',(ident,));return {'deleted':True}
  title=str(data.get('title','')).strip();content=str(data.get('content',''));images=data.get('images',[])
  if len(title)>200 or len(content)>100000:raise ValueError('标题最多200字，正文最多100000字')
  if not isinstance(images,list) or len(images)>12:raise ValueError('最多上传12张图片')
  checked=[]
  for value in images:
   if not isinstance(value,str) or len(value)>8*1024*1024+100 or not value.startswith('data:image/'):raise ValueError('图片格式或大小不正确，每张最多6MB')
   try:
    raw=base64.b64decode(value.split(',',1)[1],validate=True)
    with Image.open(io.BytesIO(raw)) as im:
     if im.format not in ('PNG','JPEG','GIF','WEBP') or im.width*im.height>40000000:raise ValueError()
     fmt=im.format.lower();im.verify()
    checked.append('data:image/'+('jpeg' if fmt=='jpeg' else fmt)+';base64,'+base64.b64encode(raw).decode())
   except Exception:raise ValueError('请选择有效的PNG、JPEG、GIF或WebP图片')
  blocks=data.get('blocks')
  if blocks is not None:
   if not isinstance(blocks,list) or len(blocks)>2000:raise ValueError('正文段落过多')
   clean=[];used=[]
   for block in blocks:
    if not isinstance(block,dict):raise ValueError('正文格式不正确')
    if block.get('type')=='text':
     value=block.get('text','')
     if not isinstance(value,str):raise ValueError('正文格式不正确')
     clean.append(dict(type='text',text=value))
    elif block.get('type')=='image':
     index=block.get('index');width=block.get('width',300)
     if type(index) is not int or not 0<=index<len(checked) or type(width) not in (int,float) or not 80<=width<=1200:raise ValueError('图片位置或尺寸不正确')
     clean.append(dict(type='image',index=index,width=round(width)));used.append(index)
    else:raise ValueError('正文格式不正确')
   if sorted(used)!=list(range(len(checked))):raise ValueError('图片与正文不一致')
   content=''.join(b['text'] for b in clean if b['type']=='text')
   if len(content)>100000:raise ValueError('正文最多100000字')
  if not title and not content.strip() and not checked:raise ValueError('请记录内容或上传图片')
  values=dict(title=title,content=content,images=checked,pinned=bool(data.get('pinned')))
  if blocks is not None:values['blocks']=clean
  ident=ident or uuid.uuid4().hex;version=old['version']+1 if old else 1
  c.execute('INSERT INTO workspace_notes VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data,version=excluded.version,updated_at=excluded.updated_at',(ident,u['id'],json.dumps(values,ensure_ascii=False),version,app.now()))
  return public(c.execute('SELECT * FROM workspace_notes WHERE id=?',(ident,)).fetchone())
