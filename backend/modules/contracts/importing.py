"""Shared history-import lifecycle, retaining original matching and confirmation rules."""
import json,re,unicodedata,hashlib
from sqlalchemy import update,select,text
from .storage import tables
from .service import get,rows,put,number,date_value,year_after,log,ApiError
from .pricing import cents,chinese_upper
from .review import SYSTEM_BASE
from .ai import call_json,AiError
EXTRACT_SYSTEM=SYSTEM_BASE+'''
任务:从已签订的历史合同中提取关键信息。
输出格式:{"title":F,"party_a":F,"party_b":F,"amount":F,"sign_date":F,"start_date":F,"end_date":F}
其中 F = {"value":值或null,"confidence":0到1之间的把握程度,"source_text":"原文片段"}。
amount 为数字(单位元);日期用 YYYY-MM-DD;公司名称去掉多余空格;找不到时 value 为 null,confidence 为 0。'''

def enqueue(conn,store,name,data,user_id):
 from .files import validate
 validate(name,data)
 # Serialize uploads within this account, including multiple files in one batch.
 # The lock lasts until commit; concurrent requests see the committed task.
 conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(current_schema() || :owner,0))"),{'owner':':contract-import:'+str(user_id)})
 task=tables['ImportTask'];file=tables['ContractFile'];sha=hashlib.sha256(data).hexdigest()
 existing=conn.execute(select(task.c.id).join(file,task.c.fileId==file.c.id).where(file.c.sha256==sha,task.c.createdBy==user_id,task.c.status.in_(['recognizing','recognized','to_confirm'])).order_by(task.c.id.desc()).limit(1)).scalar()
 if existing is not None:return existing,True
 saved=store.save(conn,name,data,'history_original',user_id)
 return put(conn,'ImportTask',dict(fileId=saved['id'],status='recognizing',createdBy=user_id)),False

def normalize_name(value):return re.sub(r'[\s()]','',unicodedata.normalize('NFKC',value or '')).lower()
def match_customer(conn,name):
 key=normalize_name(name)
 if len(key)<2:return None
 customers=rows(conn,'Customer')
 return next((c for c in customers if normalize_name(c['name'])==key),None) or next((c for c in customers if len(normalize_name(c['name']))>=4 and len(key)>=4 and (normalize_name(c['name']) in key or key in normalize_name(c['name']))),None)

def duplicate(conn,sha256=None,party_a=None,amount_cents=None,sign_date=None,exclude_file=None):
 if sha256:
  t=tables['ContractFile'];conditions=[t.c.sha256==sha256,t.c.contractId!=None]
  if exclude_file:conditions.append(t.c.id!=exclude_file)
  files=rows(conn,'ContractFile',*conditions,limit=1)
  if files:return get(conn,'Contract',files[0]['contractId'])
 if party_a and amount_cents is not None and sign_date:
  t=tables['Contract'];same=rows(conn,'Contract',t.c.totalAmountCents==amount_cents,t.c.signDate==date_value(sign_date),t.c.status!='voided');key=normalize_name(party_a)
  return next((c for c in same if normalize_name(c['partyAName'])==key),None)
 return None

def recognize(conn,task_id,provider,extracted):
 task=get(conn,'ImportTask',task_id);file=get(conn,'ContractFile',task['fileId']);t=tables['ImportTask']
 conn.execute(update(t).where(t.c.id==task_id).values(status='recognizing',errorMsg=None))
 try:
  if len(re.sub(r'\s','',extracted['text']))<10:raise ApiError('未能从文件中识别出文字')
  settings=get(conn,'ContractSettings',1)
  info=call_json(provider,'extract_info',EXTRACT_SYSTEM,'【合同全文】\n'+extracted['numberedText'],extracted)
  mapping={'title':'title','partyA':'party_a','partyB':'party_b','amount':'amount','signDate':'sign_date','startDate':'start_date','endDate':'end_date'}
  values={k:info[v]['value'] for k,v in mapping.items()};conf={k:info[v]['confidence'] for k,v in mapping.items()}
  customer=match_customer(conn,values['partyA']);dup=duplicate(conn,file['sha256'],values['partyA'],cents(values['amount']) if values['amount'] is not None else None,values['signDate'],file['id'])
  if dup:
   contract=tables['Contract']
   if not conn.execute(select(contract.c.id).where(contract.c.id==dup['id']).with_for_update(read=True,key_share=True)).first():dup=None
  low=any(v<settings['confidenceThreshold'] for k,v in conf.items() if k not in ('title','startDate'))
  values.update(text=extracted['text'][:30000],method=extracted['method'],sources={k:info[mapping[k]]['source_text'] for k in ('partyA','partyB','amount','signDate','endDate')})
  conn.execute(update(t).where(t.c.id==task_id).values(status='to_confirm' if low or dup else 'recognized',extractedJson=json.dumps(values,ensure_ascii=False),confidencesJson=json.dumps(conf),matchedCustomerId=customer['id'] if customer else None,duplicateContractId=dup['id'] if dup else None))
 except (ValueError,ApiError,AiError) as e:conn.execute(update(t).where(t.c.id==task_id).values(status='failed',errorMsg=str(e)[:200]))

def confirm(conn,id,fields,user_id):
 conn.execute(tables['ImportTask'].select().where(tables['ImportTask'].c.id==id).with_for_update()).first()
 task=get(conn,'ImportTask',id)
 if task['status']=='archived':
  if not task['contractId']:raise ApiError('已归档的合同已删除',409)
  return get(conn,'Contract',task['contractId'])
 if task['status']=='skipped':raise ApiError('这个文件已处理过')
 if task['status']=='recognizing':raise ApiError('文件还在识别中')
 party_a=str(fields.get('partyA') or '').strip();sign=date_value(fields.get('signDate'))
 if not party_a:raise ApiError('请填写甲方')
 if not sign:raise ApiError('请填写签署日期')
 end=date_value(fields.get('endDate')) or year_after(sign)
 if end<sign:raise ApiError('有效期不能早于签署日期')
 amount=cents(fields['amount']);companies=rows(conn,'OurCompany');our=next((o for o in companies if fields.get('partyB') and normalize_name(o['name'])==normalize_name(fields['partyB'])),None) or next((o for o in companies if o['isDefault']),None)
 customer_id=fields.get('customerId')
 if not customer_id and fields.get('newCustomer') is not False:
  t=tables['Customer'];existing=rows(conn,'Customer',t.c.name==party_a,limit=1);customer_id=existing[0]['id'] if existing else put(conn,'Customer',dict(name=party_a))
 contract_no=number(conn,sign.year)
 cid=put(conn,'Contract',dict(contractNo=contract_no,title=str(fields.get('title') or '').strip() or party_a+' 销售合同',source='history',status='active',archiveType='history_import',partyAName=party_a,customerId=customer_id,ourCompanyId=our['id'] if our else None,totalAmountCents=amount,amountInWords=chinese_upper(amount) if amount else None,signDate=sign,startDate=sign,endDate=end,createdBy=user_id))
 f=tables['ContractFile'];t=tables['ImportTask'];conn.execute(update(f).where(f.c.id==task['fileId']).values(contractId=cid,kind='history_original'));conn.execute(update(t).where(t.c.id==id).values(status='archived',contractId=cid,matchedCustomerId=customer_id))
 log(conn,user_id,'历史导入:确认归档','contract',cid,dict(contractNo=contract_no,taskId=id));return get(conn,'Contract',cid)

def skip(conn,id,user_id):
 task=get(conn,'ImportTask',id)
 if task['status']=='archived':raise ApiError('这个文件已归档')
 t=tables['ImportTask'];conn.execute(update(t).where(t.c.id==id).values(status='skipped'));log(conn,user_id,'历史导入:跳过','import',id)
