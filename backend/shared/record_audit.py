"""Readable admin audit views; raw audit JSON remains available and unchanged."""
import json

MODULES={'supplier_changes':'供应商变动记录','production':'生产问题记录与改进'}
FIELDS={
 'supplier_changes':{'date':'日期','category':'产品类型','material':'物料名称','old_supplier':'原供应商','new_supplier':'新供应商','reason':'变动原因','evaluation':'新供应商评价','notes':'备注'},
 'production':{'name':'问题名称','product':'所属产品','date':'发生时间','problem':'问题描述','analysis':'原因分析','improvement':'改进措施','owner':'负责人','status':'状态','completed_date':'完成时间'},
}

def parse(value):
 try:return json.loads(value) if isinstance(value,str) else dict(value or {})
 except (ValueError,TypeError):return {}

def kind_of(value):
 if value.get('kind') in MODULES:return value['kind']
 if 'old_supplier' in value or 'new_supplier' in value:return 'supplier_changes'
 if 'problem' in value and ('product' in value or 'status' in value):return 'production'
 return None

def snapshot(conn,category,target,value):
 """Capture labels for future events without changing business records."""
 result=dict(value or {})
 if not result or category not in ('work_records','work_record_options'):return result
 table=category
 row=conn.execute('SELECT * FROM '+table+' WHERE id=?',(target,)).fetchone()
 kind=kind_of(result) or (row['kind'] if row else None)
 if kind:result['kind']=kind
 if category=='work_record_options':
  if row:result.setdefault('name',row['name'])
 else:
  field={'supplier_changes':'category','production':'owner'}.get(kind)
  if field and result.get(field):
   option=conn.execute('SELECT name FROM work_record_options WHERE id=?',(result[field],)).fetchone()
   if option:result[field+'_name']=option['name']
 return result

def decorate(conn,entries):
 # Newly added modules use readable snapshots alongside the existing record modules.
 for entry in entries:
  category=entry['category']
  if category not in ('purchase_weekly','research_knowledge','research_categories','research_projects','research_project_owners'):continue
  before,after=parse(entry['before_json']),parse(entry['after_json'])
  fields={'week':'汇报周','custom_count':'定制件采购数量','custom_amount':'定制件采购金额','platform_count':'电商平台采购数量','platform_amount':'电商平台采购金额','issue_count':'物料问题次数','delay_count':'延期交付订单数','change_count':'价格变动物料数量','coordination':'协调事项','next_plan':'下周工作重点','submitted_at':'提交时间'} if category=='purchase_weekly' else {'title':'标题','body':'正文','category':'分类'} if category=='research_knowledge' else {'name':'分类名称'}
  if category=='research_projects':fields={'name':'事项名称','kind':'跟进类型','owner':'负责人','due':'计划完成时间','description':'说明','status':'状态','completed_at':'完成时间','progress_title':'进展标题','progress_content':'进展内容'}
  if category=='research_project_owners':fields={'name':'负责人名称'}
  def readable(value,key):
   raw=value.get(key)
   if key=='owner' and raw and category=='research_projects':
    row=conn.execute('SELECT name FROM research_project_owners WHERE id=?',(raw,)).fetchone()
    return row['name'] if row else str(raw)
   if key=='status':return {'pending':'待办','active':'进行中','completed':'已完成'}.get(raw,'未填写')
   if key=='kind':return {'product':'产品开发','problem':'问题解决'}.get(raw,'未填写')
   if key=='category' and raw:
    row=conn.execute('SELECT name FROM research_categories WHERE id=?',(raw,)).fetchone()
    return row['name'] if row else str(raw)
   return str(raw) if raw is not None and raw!='' else '未填写'
  deleted=after.get('deleted')
  entry['display']={'module':{'research_projects':'项目进度管控','research_project_owners':'项目负责人选项','purchase_weekly':'采购工作周报','research_knowledge':'研发知识库','research_categories':'知识库分类'}[category],'action':'删除' if deleted else '提交' if category=='purchase_weekly' and after.get('submitted_at') else '新增' if not before else '修改','title':after.get('title') or before.get('title') or after.get('week') or after.get('name') or before.get('name') or '记录','changes':[{'label':'记录状态','before':'存在','after':'已删除'}] if deleted else [{'label':label,'before':readable(before,key),'after':readable(after,key)} for key,label in fields.items() if before.get(key)!=after.get(key)]}
 relevant=[x for x in entries if x['category'] in ('work_records','work_record_options')]
 if not relevant:return entries
 ids={x['target_id'] for x in relevant if x['category']=='work_record_options'}
 parsed={}
 for x in relevant:
  before,after=parse(x['before_json']),parse(x['after_json']);parsed[x['id']]=(before,after)
  for data in (before,after):
   for key in ('category','owner'):
    if data.get(key):ids.add(data[key])
 options={};history={}
 if ids:
  marks=','.join('?' for _ in ids);args=tuple(ids)
  options={r['id']:dict(r) for r in conn.execute('SELECT * FROM work_record_options WHERE id IN ('+marks+')',args)}
  for row in conn.execute("SELECT id,target_id,before_json,after_json FROM configuration_audit WHERE category='work_record_options' AND target_id IN ("+marks+") ORDER BY id",args):history.setdefault(row['target_id'],[]).append(dict(row))
 def option_name(ident,event_id):
  if not ident:return '未设置'
  events=history.get(ident,[])
  for event in reversed(events):
   if event['id']<=event_id:
    name=parse(event['after_json']).get('name') or parse(event['before_json']).get('name')
    if name:return name
  for event in events:
   if event['id']>event_id and parse(event['before_json']).get('name'):return parse(event['before_json'])['name']
  return options[ident]['name']+'（当前名称）' if ident in options else '历史选项（名称未记录）'
 for x in relevant:
  before,after=parsed[x['id']];kind=kind_of(after) or kind_of(before)
  if x['category']=='work_record_options':kind=kind or options.get(x['target_id'],{}).get('kind')
  module=MODULES.get(kind,'工作记录')
  deleted=bool(after.get('deleted'));action='删除' if deleted else '新增' if not before else '修改'
  if x['category']=='work_record_options':
   noun={'supplier_changes':'产品类型','production':'负责人'}.get(kind,'下拉选项')
   title=after.get('name') or before.get('name') or option_name(x['target_id'],x['id'])
   fields={'name':'选项名称'};module+=' · '+noun
  else:
   title=after.get('material') or after.get('name') or before.get('material') or before.get('name') or '历史记录（名称未记录）'
   fields=FIELDS.get(kind,{})
  def value(data,key):
   raw=data.get(key)
   if raw is None or raw=='':return '未设置'
   if key in ('category','owner'):return data.get(key+'_name') or option_name(raw,x['id'])
   if key in ('old_supplier','new_supplier'):return data.get(key+'_name') or data.get(key) or '—'
   if key=='status':return {'pending':'待处理','processing':'处理中','completed':'已完成'}.get(raw,str(raw))
   return str(raw)
  changes=[]
  if deleted:changes=[{'label':'记录状态','before':'存在','after':'已删除'}]
  else:
   for key,label in fields.items():
    if before.get(key)!=after.get(key):changes.append({'label':label,'before':value(before,key),'after':value(after,key)})
  x['display']={'module':module,'action':action,'title':title,'changes':changes}
 return entries
