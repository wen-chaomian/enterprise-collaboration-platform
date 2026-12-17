"""Single-record procedures using the existing guide scope and edit grant."""
import json
import uuid
def handle(app,c,user,method,data,scope,editable):
 def public(r):return dict(json.loads(r['data']),id=r['id'],updated_at=r['updated_at'])
 ident=data.get('id');old=c.execute("SELECT * FROM job_guide_rows WHERE id=? AND scope=? AND kind='processes'",(ident,scope)).fetchone() if ident else None
 if ident and not old:raise ValueError('流程不存在')
 if method=='GET':return {'scope':scope,'canEdit':editable,'items':[public(r) for r in c.execute("SELECT * FROM job_guide_rows WHERE scope=? AND kind='processes' ORDER BY updated_at DESC,position DESC",(scope,))]}
 before=public(old) if old else {}
 if (ident or data.get('delete')) and not editable:raise PermissionError('未分配编辑权限，可以创建流程')
 if old and data.get('version')!=before.get('version'):raise ValueError('流程已被更新，当前输入已保留，请重新读取后修改')
 if data.get('delete'):
  if not old:raise ValueError('请选择流程')
  c.execute('DELETE FROM job_guide_rows WHERE id=?',(ident,));result={'deleted':True}
 else:
  name=str(data.get('name','')).strip();usage=str(data.get('usage','')).strip();steps=data.get('steps')
  if not name or len(name)>200 or len(usage)>5000:raise ValueError('请填写流程名称（最多200字），适用情况最多5000字')
  if not isinstance(steps,list) or not 1<=len(steps)<=100:raise ValueError('请填写1至100个操作步骤')
  checked=[]
  for s in steps:
   if not isinstance(s,dict):raise ValueError('步骤格式不正确')
   title=str(s.get('title','')).strip();content=str(s.get('content','')).strip()
   if not title or not content or len(title)>200 or len(content)>10000:raise ValueError('每个步骤需填写名称和内容，名称最多200字、内容最多10000字')
   checked.append(dict(title=title,content=content))
  values=dict(name=name,usage=usage,steps=checked,creator_id=before.get('creator_id',user['id']),creator=before.get('creator',user['name']),version=before.get('version',0)+1)
  ident=ident or uuid.uuid4().hex;position=old['position'] if old else c.execute('SELECT COALESCE(MAX(position),0)+1 FROM job_guide_rows').fetchone()[0]
  c.execute('INSERT INTO job_guide_rows VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data,updated_at=excluded.updated_at',(ident,scope,'processes',json.dumps(values,ensure_ascii=False),position,app.now()))
  result=public(c.execute('SELECT * FROM job_guide_rows WHERE id=?',(ident,)).fetchone())
 app.master.audit(c,'job_guides',ident,user,{**before,'scope':scope,'kind':'processes'},{**result,'scope':scope,'kind':'processes'})
 return result
