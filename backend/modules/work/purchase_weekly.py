"""One immutable submission per account and reporting week; partial drafts allowed."""
import json
from datetime import date,timedelta
from decimal import Decimal,InvalidOperation
NUMBERS={'custom_count':'定制件采购数量','custom_amount':'定制件采购金额','platform_count':'电商平台采购数量','platform_amount':'电商平台采购金额','issue_count':'物料问题次数','delay_count':'延期交付订单数','change_count':'价格变动物料数量'}
TEXTS={'coordination':'需要协调或配合解决的事项','next_plan':'下周工作重点'}
def init(conn):
 conn.execute('CREATE TABLE IF NOT EXISTS purchase_weekly(owner_id INTEGER NOT NULL,week TEXT NOT NULL,data TEXT NOT NULL,submitted_at TEXT NOT NULL DEFAULT \'\',updated_at TEXT NOT NULL,PRIMARY KEY(owner_id,week))')
def public(row):
 start=date.fromisoformat(row['week']);submitted=row['submitted_at']
 return {**json.loads(row['data']),'week':row['week'],'submitted_at':submitted,'updated_at':row['updated_at'],'late':bool(submitted and submitted[:10]>(start+timedelta(days=6)).isoformat())}
def handle(app,user,method,data):
 if user['role']!='purchase':raise PermissionError('仅采购人员可使用采购工作周报')
 today=date.fromisoformat(app.now()[:10])
 try:
  start=date.fromisoformat(data.get('week',''));assert start.weekday()==0 and start<=today
 except (ValueError,TypeError,AssertionError):raise ValueError('请选择本周或之前的周次')
 week=start.isoformat()
 with app.db() as conn:
  if method=='GET':return {'items':[public(r) for r in conn.execute('SELECT * FROM purchase_weekly WHERE owner_id=? ORDER BY week DESC',(user['id'],))],'week':week,'reporter':user['name']}
  conn.execute('BEGIN IMMEDIATE')
  old=conn.execute('SELECT * FROM purchase_weekly WHERE owner_id=? AND week=?',(user['id'],week)).fetchone()
  if old and old['submitted_at']:raise ValueError('该周周报已提交，不可修改或重复提交')
  submit=data.get('submit') is True;values={}
  for key,label in NUMBERS.items():
   raw=str(data.get(key,'')).strip()
   if not raw:
    if submit:raise ValueError('请填写'+label)
    values[key]='';continue
   try:
    n=Decimal(raw)
    if not n.is_finite() or n<0 or n>Decimal('999999999999'):raise ValueError()
    if key.endswith('amount'):
     if n!=n.quantize(Decimal('.01')):raise ValueError()
     values[key]=format(n,'.2f')
    else:
     if n!=n.to_integral_value():raise ValueError()
     values[key]=str(int(n))
   except (InvalidOperation,ValueError):raise ValueError(label+'须为非负'+('金额，最多两位小数' if key.endswith('amount') else '整数'))
  for key,label in TEXTS.items():
   value=str(data.get(key,'')).strip()
   if (submit and not value) or len(value)>5000:raise ValueError('请填写'+label+'（最多5000字）')
   values[key]=value
  tm=app.now();submitted=tm if submit else ''
  conn.execute('INSERT INTO purchase_weekly VALUES(?,?,?,?,?) ON CONFLICT(owner_id,week) DO UPDATE SET data=excluded.data,submitted_at=excluded.submitted_at,updated_at=excluded.updated_at',(user['id'],week,json.dumps(values,ensure_ascii=False),submitted,tm))
  result=public(conn.execute('SELECT * FROM purchase_weekly WHERE owner_id=? AND week=?',(user['id'],week)).fetchone())
  app.master.audit(conn,'purchase_weekly',str(user['id'])+':'+week,user,public(old) if old else {},result)
  return result
