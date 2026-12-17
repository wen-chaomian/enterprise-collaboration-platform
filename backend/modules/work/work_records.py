"""Account-private supplier changes and production improvements."""
import json
import re
from decimal import Decimal
import uuid
from datetime import date
from modules.repair import repair_modules
from modules.research import research_workspace

SCHEMAS={
 'supplier_changes':('date','category','material','old_supplier','old_supplier_price','new_supplier','new_supplier_price','reason','evaluation','notes'),
 'production':('name','product','date','problem','analysis','improvement','owner','status','completed_date'),
}
OPTIONS={'supplier_changes':'category','production':'owner'}

def init(conn):
 conn.executescript('''CREATE TABLE IF NOT EXISTS work_records(id TEXT PRIMARY KEY,owner_user_id INTEGER NOT NULL,kind TEXT NOT NULL,data TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
 CREATE INDEX IF NOT EXISTS work_records_scope ON work_records(owner_user_id,kind);
 CREATE TABLE IF NOT EXISTS work_record_options(id TEXT PRIMARY KEY,owner_user_id INTEGER NOT NULL,kind TEXT NOT NULL,name TEXT NOT NULL,deleted INTEGER NOT NULL DEFAULT 0);
 CREATE UNIQUE INDEX IF NOT EXISTS work_record_option_name ON work_record_options(owner_user_id,kind,name) WHERE deleted=0;''')

def authorize(user,kind):
 if kind not in SCHEMAS:raise ValueError('记录类型不正确')
 if kind=='supplier_changes':
  if user['role']!='purchase':raise PermissionError('仅采购账号可以使用此模块')
 elif user['role']=='research':research_workspace.require(user,'production')
 else:
  if user['role'] not in ('repair','supplier'):raise PermissionError('仅维修端账号可以使用此模块')
  repair_modules.require(user,'production',True)

def public(row):
 values=json.loads(row['data'])
 if row['kind']=='supplier_changes':
  for key in ('old_supplier','new_supplier'):
   if key+'_name' in values:values[key]=values.pop(key+'_name')
 return {**values,'id':row['id'],'created_at':row['created_at'],'updated_at':row['updated_at']}

def valid_date(value,label,optional=False):
 if optional and not value:return
 try:date.fromisoformat(value)
 except (ValueError,TypeError):raise ValueError('请填写有效的'+label)

def handle(app,user,method,path,data):
 kind=data.get('kind');authorize(user,kind)
 with app.db() as conn:
  if method=='GET':
   result={'items':[public(r) for r in conn.execute('SELECT * FROM work_records WHERE owner_user_id=? AND kind=? ORDER BY updated_at DESC,rowid DESC',(user['id'],kind))], 'options':[dict(r) for r in conn.execute('SELECT id,name,deleted FROM work_record_options WHERE owner_user_id=? AND kind=? ORDER BY rowid',(user['id'],kind))]}
   return result
  conn.execute('BEGIN IMMEDIATE')
  option=path.endswith('/options')
  if option:return save_option(app,conn,user,kind,data)
  if 'changes' in data:
   changes=data['changes']
   if not isinstance(changes,list) or len(changes)>1000 or any(not isinstance(x,dict) or not x.get('id') for x in changes) or len({x['id'] for x in changes})!=len(changes):raise ValueError('批量修改数据不正确')
   for change in changes:save_record(app,conn,user,kind,change)
   return {'saved':len(changes)}
  return save_record(app,conn,user,kind,data)

def save_option(app,conn,user,kind,data):
 ident=data.get('id');old=conn.execute('SELECT * FROM work_record_options WHERE id=? AND owner_user_id=? AND kind=?',(ident,user['id'],kind)).fetchone() if ident else None
 if ident and (not old or old['deleted']):raise ValueError('选项不存在或已删除')
 if data.get('delete') is True:
  if not old:raise ValueError('请选择选项')
  conn.execute('UPDATE work_record_options SET deleted=1 WHERE id=?',(ident,));result={'deleted':True}
 else:
  name=str(data.get('name','')).strip()
  if not name or len(name)>100:raise ValueError('选项名称需为1至100字')
  if conn.execute('SELECT 1 FROM work_record_options WHERE owner_user_id=? AND kind=? AND name=? AND deleted=0 AND id!=?',(user['id'],kind,name,ident or '')).fetchone():raise ValueError('选项名称已存在')
  if old:conn.execute('UPDATE work_record_options SET name=? WHERE id=?',(name,ident))
  else:
   ident=uuid.uuid4().hex;conn.execute('INSERT INTO work_record_options(id,owner_user_id,kind,name) VALUES(?,?,?,?)',(ident,user['id'],kind,name))
  result={'id':ident,'name':name,'deleted':0}
 app.master.audit(conn,'work_record_options',ident,user,dict(old) if old else {},result)
 return result

def save_record(app,conn,user,kind,data):
 ident=data.get('id');old=conn.execute('SELECT * FROM work_records WHERE id=? AND owner_user_id=? AND kind=?',(ident,user['id'],kind)).fetchone() if ident else None
 if ident and not old:raise ValueError('记录不存在，请刷新')
 if data.get('delete') is True:
  if not old:raise ValueError('请选择记录')
  conn.execute('DELETE FROM work_records WHERE id=?',(ident,));app.master.audit(conn,'work_records',ident,user,public(old),{'deleted':True});return {'deleted':True}
 previous=public(old) if old else {}
 values={k:str(data.get(k,previous.get(k,''))).strip() for k in SCHEMAS[kind]}
 if any(len(v)>5000 for v in values.values()):raise ValueError('单个字段最多5000字')
 valid_date(values['date'],'日期')
 required='material' if kind=='supplier_changes' else 'name'
 if not values[required]:raise ValueError('请填写'+('物料名称' if kind=='supplier_changes' else '问题名称'))
 option=OPTIONS[kind]
 if values[option]:
  row=conn.execute('SELECT * FROM work_record_options WHERE id=? AND owner_user_id=? AND kind=?',(values[option],user['id'],kind)).fetchone()
  if not row or (row['deleted'] and previous.get(option)!=values[option]):raise ValueError('所选选项不可用')
 if kind=='supplier_changes':
  for key in ('old_supplier','new_supplier'):
   if not values[key]:raise ValueError('请填写'+('原供应商' if key=='old_supplier' else '新供应商'))
  if values['old_supplier']==values['new_supplier']:raise ValueError('原供应商和新供应商不能相同')
  for key,label in (('old_supplier_price','原供应商价'),('new_supplier_price','新供应商价')):
   value=values[key]
   if value:
    if not re.fullmatch(r'\d+(?:\.\d{1,2})?',value) or Decimal(value)>Decimal('1000000000'):raise ValueError(label+'须为0至1000000000的金额，最多两位小数')
    values[key]=format(Decimal(value),'.2f')
 else:
  values['status']=values['status'] or 'pending'
  if values['status'] not in ('pending','processing','completed'):raise ValueError('状态不正确')
  if values['status']=='completed' and not values['completed_date']:values['completed_date']=app.now()[:10]
  valid_date(values['completed_date'],'完成时间',True)
  if values['completed_date'] and values['completed_date']<values['date']:raise ValueError('完成时间不能早于发生时间')
 tm=app.now();payload=json.dumps(values,ensure_ascii=False)
 if old:conn.execute('UPDATE work_records SET data=?,updated_at=? WHERE id=?',(payload,tm,ident))
 else:
  ident=uuid.uuid4().hex;conn.execute('INSERT INTO work_records VALUES(?,?,?,?,?,?)',(ident,user['id'],kind,payload,tm,tm))
 result=public(conn.execute('SELECT * FROM work_records WHERE id=?',(ident,)).fetchone());app.master.audit(conn,'work_records',ident,user,public(old) if old else {},result);return result
