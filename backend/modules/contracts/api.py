"""FastAPI contract boundary. Only active platform customer-service accounts enter."""
import io,json,re,os,mimetypes,smtplib
from time import perf_counter
from datetime import datetime,timedelta,timezone
from email.message import EmailMessage
from urllib.parse import quote
from pathlib import Path
from fastapi import Request
from fastapi.responses import JSONResponse,Response
from fastapi.encoders import jsonable_encoder
from starlette.concurrency import run_in_threadpool
from pydantic import ValidationError
from sqlalchemy import text as sql_text,select,update,delete,func,or_
from sqlalchemy.exc import IntegrityError
from .storage import tables
from . import service as s,configuration as cfg,files,review,importing
from .dashboard import dashboard,badges
from .documents import clauses,paragraphs,fill_template
from .ai import call_json,AiError

MIME={'pdf':'application/pdf','xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','png':'image/png'}
def download(data,name,mime=None,inline=False):
 return Response(data,media_type=mime or mimetypes.guess_type(name)[0] or 'application/octet-stream',headers={'Content-Disposition':('inline' if inline else 'attachment')+"; filename*=UTF-8''"+quote(name),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Content-Security-Policy':"sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:"})
def actor(core,token,admin=False):
 with core.db() as conn:
  u=conn.execute('SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires_at>? AND u.enabled=1 AND u.approved=1',(token,datetime.now().isoformat())).fetchone()
 if not u:raise s.ApiError('请先登录',401)
 if admin:
  if u['role']!='admin':raise s.ApiError('仅管理员可配置 AI',403)
 else:
  authorize(dict(u))
 return dict(u)
def authorize(user):
 from modules.repair.service_modules import assigned
 if user['role']!='service' or 'contracts' not in assigned(user):raise s.ApiError('未分配合同管理权限',403)

def names(core):
 with core.db() as conn:return {r['id']:r['name'] for r in conn.execute('SELECT id,name FROM users')}
def public_report(data):
 return {k:v for k,v in data.items() if k not in ('conditions','sourceHash')}

def perform_review(conn,store,user_id,title,inputs,contract_id=None,file_id=None,timings=None,reference_id=None):
 record=tables['ReviewRecord'];attachment=tables['ContractFile']
 if contract_id:
  identity=f'contract:{contract_id}'
  prior=select(record.c.summaryJson).where(record.c.contractId==contract_id)
 else:
  digest=s.get(conn,'ContractFile',file_id)['sha256']
  identity='file:'+digest
  prior=select(record.c.summaryJson).join(attachment,attachment.c.id==record.c.fileId).where(
   record.c.contractId.is_(None),record.c.trigger=='standalone',attachment.c.sha256==digest)
 conn.execute(sql_text('SELECT pg_advisory_xact_lock(hashtextextended(:key,0))'),{'key':f'review:{user_id}:{identity}'})
 if reference_id is not None:
  prior=prior.where(record.c.id==int(reference_id))
 row=conn.execute(prior.order_by(record.c.id.desc()).limit(1)).first()
 if reference_id is not None and row is None:raise s.ApiError('找不到本合同的参考审核记录',404)
 previous=json.loads(row[0] or '{}') if row else {}
 started=perf_counter()
 baseline='\n'.join(clauses(files.template_text(conn,store)))
 out=review.run_engine(conn,cfg.provider(conn,store.root),**inputs,baseline=baseline,timings=timings,previous=previous)
 if timings is not None:
  timings['totalMs']=round(timings['sourceMs']+(perf_counter()-started)*1000,1)
  out['timings']=timings
 rec=review.save_review(conn,out,title,'create_flow' if contract_id else 'standalone',user_id,contract_id,file_id)
 return {'recordId':rec['id'],**public_report(out)}

def review_view(conn,id,people):
 r=s.get(conn,'ReviewRecord',id);i=tables['ReviewIssue'];d=tables['ReviewDecision'];decisions=s.rows(conn,'ReviewDecision',d.c.recordId==id,order=d.c.id.desc())
 return {**{k:r[k] for k in ('id','contractId','title','maxLevel','status','createdAt')},'canRepeat':bool(r['contractId'] or r['fileId']),'summary':public_report(json.loads(r['summaryJson'] or '{}')),'issues':s.rows(conn,'ReviewIssue',i.c.recordId==id,order=i.c.id),'decisions':[dict(d,decidedByName=people.get(d['decidedBy'],'系统')) for d in decisions]}
def contract_review_input(conn,rt,id):
 c=s.get(conn,'Contract',id)
 if c['source']=='customer':
  t=tables['ContractFile'];fs=s.rows(conn,'ContractFile',t.c.contractId==id,t.c.kind=='original_customer',order=t.c.id.desc(),limit=1)
  if not fs:raise s.ApiError('请先上传客户合同')
  f=fs[0];ex,reused=files.stored_text(conn,rt.store,f);return dict(paragraphs=ex['paragraphs'],scope='customer',method=ex['method']),f['id'],reused
 co=s.get(conn,'OurCompany',c['ourCompanyId']) if c['ourCompanyId'] else {};body,_=fill_template(clauses(files.template_text(conn,rt.store,c['templateVersionId'])),c)
 ps=paragraphs('\n'.join([f'甲方:{c["partyAName"]} 地址:{c["partyAAddress"] or ""} 联系人:{c["partyAContact"] or ""}',f'乙方:{co.get("name","")} 地址:{co.get("address") or ""} 联系人:{co.get("contact") or ""}',*body]))
 return dict(paragraphs=ps,scope='ours',structured=dict(partyAName=c['partyAName'],partyAAddress=c['partyAAddress'],partyAContact=c['partyAContact'],ourName=co.get('name'),ourAddress=co.get('address'),ourContact=co.get('contact'),signDate=c['signDate'],endDate=c['endDate'],totalAmountCents=c['totalAmountCents'],amountInWords=c['amountInWords'])),None,False

def run(rt,user,method,path,q,b,upload,_operation=None):
 from .graph import eligible,record_result
 admin=user['role']=='admin'
 if path.strip('/').split('/')[0] in ('settings','rules'):
  if not admin:raise s.ApiError('仅管理员可配置 AI',403)
 else:
  authorize(user)
 if not admin and _operation is None and eligible(method,path):return rt.workflows.request(user,method,path,q,b,upload)
 allowed=next((methods for pattern,methods in json.loads(Path(__file__).with_name('route-methods.json').read_text()) if re.fullmatch(pattern,path.strip('/'))),None)
 if allowed is None:raise s.ApiError('接口不存在',404)
 if method not in allowed:raise s.ApiError('方法不支持',405)
 uid=user['id'];parts=path.strip('/').split('/') if path.strip('/') else [];store=rt.store;deferred=[]
 def uploaded():
  if not upload:raise s.ApiError('请选择文件')
  return upload['name'],upload['data']
 with (rt.engine.begin() if admin else rt.account(uid)) as conn:
  people=names(rt.core)
  if not parts:
   if method=='GET':
    result=s.list_contracts(conn,q,user)
    for c in result['items']:c['createdByName']=people.get(c['createdBy'],'系统')
   elif method=='POST':c=s.create(conn,b,user);result={'id':c['id'],'contractNo':c['contractNo']}
   else:raise s.ApiError('方法不支持',405)
  elif parts==['dashboard']:result=dashboard(conn,user)
  elif parts==['badges']:result=badges(conn)
  elif parts==['companies']:
   result=cfg.companies(conn) if method=='GET' else cfg.save_company(conn,b,uid)
  elif parts[0]=='companies' and len(parts)==2:result=cfg.save_company(conn,b,uid,int(parts[1]))
  elif parts[0]=='companies' and len(parts)==3 and parts[2]=='seals':
   name,data=uploaded();result=cfg.seal_upload(conn,store,int(parts[1]),b.get('name'),name,data,uid)
  elif parts[0]=='seals':
   id=int(parts[1])
   if method=='DELETE':result=cfg.delete_seal(conn,store,id,uid)
   elif len(parts)==3 and parts[2]=='image':seal=s.get(conn,'CompanySeal',id);result=download(store.read(conn,seal['imagePath']),'seal.png',inline=True)
   else:raise s.ApiError('方法不支持',405)
  elif parts==['settings']:
   result=cfg.settings_view(conn) if method=='GET' else cfg.save_settings(conn,store.root,b,uid)
  elif parts==['settings','models']:result=cfg.available_models(conn,store.root,b)
  elif parts==['settings','test']:
   try:
    provider=cfg.provider(conn,store.root);provider.ping();result={'ok':True,'provider':provider.kind,'message':'当前为演示模式(mock),无需连接 AI 服务' if provider.kind=='mock' else '连接正常'}
   except Exception:result={'ok':False,'message':'连接失败,请检查接口地址、密钥和模型名称'}
  elif parts[0]=='template':
   if len(parts)==1:
    if method=='GET':result=cfg.template(conn)
    else:name,data=uploaded();result=cfg.upload_template(conn,store,name,data,str(b.get('changeNote') or ''),uid)
   elif parts[1]=='text':result={'paragraphs':clauses(files.template_text(conn,store,int(q['version']) if q.get('version') else cfg.template(conn)['currentVersionId']))}
   else:
    id=int(q['version']) if q.get('version') else cfg.template(conn)['currentVersionId'];v=s.get(conn,'ContractTemplateVersion',id);result=download(store.read(conn,v['filePath']),f'销售合同模板-v{v["versionNo"]}.docx')
  elif parts==['customers']:
   t=tables['Customer'];query=q.get('q','').strip();result={'items':s.rows(conn,'Customer',or_(t.c.name.contains(query),t.c.creditCode.contains(query)),order=t.c.updatedAt.desc(),limit=10) if query else []}
  elif parts[0] in ('brands','product-names'):
   model='Brand' if parts[0]=='brands' else 'ProductName';t=tables[model]
   if method=='GET':result={'items':s.rows(conn,model,order=t.c.name if model=='Brand' else t.c.lastUsedAt.desc(),limit=None if model=='Brand' else 300)}
   elif method=='DELETE':id=int(parts[1]);s.get(conn,model,id);conn.execute(delete(t).where(t.c.id==id));result={'ok':True}
   else:
    name=str(b.get('name') or '').strip()
    if not name or len(name)>50:raise s.ApiError('品牌名称不能为空且最长50个字')
    if len(parts)==2:id=int(parts[1]);s.get(conn,model,id);conn.execute(update(t).where(t.c.id==id).values(name=name))
    else:id=s.put(conn,model,dict(name=name))
    s.log(conn,uid,'保存品牌','brand',id,dict(name=name));result=s.get(conn,model,id)
  elif parts[0]=='rules':
   t=tables['ReviewRule']
   if parts==['rules','test']:
    name,data=uploaded();ex=files.extract(data,name)
    previous=json.loads(b.get('previousTest') or '{}')
    if not isinstance(previous,dict) or not isinstance(previous.get('ruleResults',[]),list):raise s.ApiError('测试记录无效')
    result=public_report(review.run_engine(conn,cfg.provider(conn,store.root),ex['paragraphs'],str(b.get('scope') or 'customer'),method=ex['method'],baseline='\n'.join(clauses(files.template_text(conn,store))),previous=previous))
   elif method=='GET':
    from .cache_versions import current_rules
    result={'items':current_rules(conn)}
   elif method=='PATCH':
    id=int(parts[1]);s.get(conn,'ReviewRule',id)
    if type(b.get('enabled')) is not bool:raise s.ApiError('启用状态无效')
    conn.execute(update(t).where(t.c.id==id).values(enabled=b['enabled']));result=s.get(conn,'ReviewRule',id);s.log(conn,uid,'启用审核规则' if b['enabled'] else '停用审核规则','rule',id)
   else:result=cfg.save_rule(conn,b,uid,int(parts[1]) if len(parts)>1 else None)
  elif parts[0]=='review':
   t=tables['ReviewRecord'];it=tables['ReviewIssue'];dt=tables['ReviewDecision']
   if len(parts)==1:
    result={'items':[{**{k:r[k] for k in ('id','contractId','title','maxLevel','status','createdAt')},'decided':bool(s.rows(conn,'ReviewDecision',dt.c.recordId==r['id'],limit=1))} for r in s.rows(conn,'ReviewRecord',t.c.trigger!='rule_test',order=t.c.id.desc(),limit=50)]}
   elif parts[1]=='upload':
    name,data=uploaded();f=store.save(conn,name,data,'review_upload',uid)
    ex,_=files.stored_text(conn,store,f)
    result=perform_review(conn,store,uid,name,{**ex,'scope':str(b.get('scope') or 'customer')},file_id=f['id'])
   else:
    id=int(parts[1]);rec=s.get(conn,'ReviewRecord',id);action=parts[2] if len(parts)>2 else ''
    if not action:result=review_view(conn,id,people)
    elif action=='repeat':
     if rec['contractId'] or not rec['fileId']:raise s.ApiError('此记录没有独立审核原件')
     f=s.get(conn,'ContractFile',rec['fileId']);ex,_=files.stored_text(conn,store,f)
     scope=json.loads(rec['summaryJson'] or '{}').get('reviewScope','customer')
     result=perform_review(conn,store,uid,rec['title'],{**ex,'scope':scope},file_id=f['id'],reference_id=id)
    elif action=='issues':
     for i in b.get('issues',[]):
      if type(i.get('selected')) is not bool or len(str(i.get('suggestion','')))>2000:raise s.ApiError('修改建议格式不正确')
      conn.execute(update(it).where(it.c.id==i['id'],it.c.recordId==id).values(selected=i['selected'],suggestion=str(i.get('suggestion',''))))
     result={'note':review.customer_note(s.rows(conn,'ReviewIssue',it.c.recordId==id,order=it.c.id))}
    elif action=='decision':
     if b.get('decision') not in ('pass','revise','continue_original'):raise s.ApiError('处理结果无效')
     if b.get('customerReply') not in (None,'all','part','none') or b.get('modifyMode') not in (None,'auto','manual'):raise s.ApiError('客户回复无效')
     values={k:b[k] for k in ('decision','customerReply','modifyMode','bossConfirmed','bossConfirmNote') if k in b};values.update(recordId=id,decidedBy=uid);did=s.put(conn,'ReviewDecision',values)
     if rec['contractId'] and b.get('bossConfirmed'):
      c=tables['Contract'];conn.execute(update(c).where(c.c.id==rec['contractId']).values(bossConfirmed=True,bossConfirmNote=b.get('bossConfirmNote')));s.log(conn,uid,'勾选已和BOSS确认','contract',rec['contractId'])
     s.log(conn,uid,'处理审核结果','review',id,dict(decision=b['decision']));result={'id':did}
    elif action=='revise':
     conditions=[it.c.recordId==id,it.c.id.in_(b['issueIds'])] if isinstance(b.get('issueIds'),list) else [it.c.recordId==id,it.c.selected==True];issues=s.rows(conn,'ReviewIssue',*conditions,order=it.c.id);items=[dict(clause_ref=i['clauseRef'] or '',original_text=i['originalText'] or '',suggestion=i['suggestion'] or i['problem']) for i in issues]
     result=call_json(cfg.provider(conn,store.root),'auto_revise',review.SYSTEM_BASE+'\n任务:根据修改建议,改写合同中对应的条款原文。输出格式:{"revisions":[{"clause_ref":"条款位置","original_text":"原条款原文","revised_text":"修改后的完整条款文本"}]}\n要求:只改建议涉及的内容,语气与合同原文一致。','\n\n'.join(f'{n+1}. 条款:{i["clause_ref"]}\n原文:{i["original_text"]}\n建议:{i["suggestion"]}' for n,i in enumerate(items)),{'items':items}) if items else {'revisions':[]}
    elif action=='note':
     note=b.get('note') if method=='POST' else None
     if note is None:note=review.customer_note(s.rows(conn,'ReviewIssue',it.c.recordId==id,order=it.c.id))
     result=download(files.note_docx(rec['title'] or '合同',str(note)),'合同修改意见.docx')
    else:raise s.ApiError('接口不存在',404)
  elif parts[0]=='import':
   t=tables['ImportTask']
   if len(parts)==1:
    if method=='GET':
     items=[]
     for task in s.rows(conn,'ImportTask',order=t.c.id.desc(),limit=100):f=s.get(conn,'ContractFile',task['fileId']);items.append(dict(task,fileName=f['fileName'],extracted=json.loads(task['extractedJson']) if task['extractedJson'] else None))
     result={'items':items}
    else:
     result={'items':[]}
     for file in (upload or {}).get('all',[]):
      try:
       id,reused=importing.enqueue(conn,store,file['name'],file['data'],uid)
       if not reused:deferred.append(id)
       result['items'].append({'fileName':file['name'],'id':id,'reused':reused})
      except s.ApiError as e:result['items'].append({'fileName':file['name'],'error':e.message})
     if not result['items']:raise s.ApiError('请选择文件')
     s.log(conn,uid,'历史导入:上传','import',None,{'count':len(deferred)})
   else:
    id=int(parts[1]);task=s.get(conn,'ImportTask',id);action=parts[2] if len(parts)>2 else ''
    if not action:
     f=s.get(conn,'ContractFile',task['fileId']);cust=s.get(conn,'Customer',task['matchedCustomerId']) if task['matchedCustomerId'] else None;dup=s.get(conn,'Contract',task['duplicateContractId']) if task['duplicateContractId'] else None
     result=dict(id=id,status=task['status'],contractId=task['contractId'],errorMsg=task['errorMsg'],fileId=f['id'],fileName=f['fileName'],extracted=json.loads(task['extractedJson']) if task['extractedJson'] else None,confidences=json.loads(task['confidencesJson']) if task['confidencesJson'] else None,threshold=cfg.settings(conn)['confidenceThreshold'],matchedCustomer={k:cust[k] for k in ('id','name')} if cust else None,duplicate={k:dup[k] for k in ('id','contractNo')} if dup else None)
    elif action=='confirm':c=importing.confirm(conn,id,b,uid);result={'contractId':c['id'],'id':c['id'],'contractNo':c['contractNo']}
    elif action=='skip':importing.skip(conn,id,uid);result={'ok':True}
    elif action=='retry':
     if task['status'] in ('archived','skipped'):raise s.ApiError('这个文件已处理过')
     conn.execute(update(t).where(t.c.id==id).values(status='recognizing',errorMsg=None));deferred.append(id);result={'ok':True}
    else:raise s.ApiError('接口不存在',404)
  elif parts[0]=='files':
   f=s.get(conn,'ContractFile',int(parts[1]));data=store.read(conn,f['storagePath'])
   if q.get('view')=='html' and f['fileName'].lower().endswith('.docx'):
    import mammoth
    body=mammoth.convert_to_html(io.BytesIO(data)).value
    html="<!doctype html><meta charset='utf-8'><style>body{font-family:'PingFang SC','Microsoft YaHei',sans-serif;font-size:14px;line-height:1.9;padding:24px 32px;color:#111}table{border-collapse:collapse}td,th{border:1px solid #999;padding:4px 8px}</style>"+body
    result=download(html.encode(),'preview.html','text/html',True)
   else:result=download(data,f['fileName'],inline=q.get('download')!='1')
  elif parts==['logs']:
   t=tables['OperationLog'];conditions=[]
   if q.get('userId'):conditions.append(t.c.userId==int(q['userId']))
   if q.get('action'):conditions.append(t.c.action.contains(q['action']))
   if q.get('from'):conditions.append(t.c.createdAt>=s.date_value(q['from']))
   if q.get('to'):conditions.append(t.c.createdAt<s.date_value(q['to'])+timedelta(days=1))
   all_rows=s.rows(conn,'OperationLog',*conditions,order=t.c.id.desc());page=max(1,int(q.get('page',1)))
   result=dict(users=[dict(id=uid,displayName=people.get(uid,'客服'))],total=len(all_rows),page=page,pageSize=20,items=[dict(id=r['id'],at=r['createdAt'],by=people.get(r['userId'],'系统'),action=r['action'],targetType=r['targetType'],targetId=r['targetId'],detail=json.loads(r['detailJson']) if r['detailJson'] else None) for r in all_rows[(page-1)*20:page*20]])
  elif parts==['export']:
   from openpyxl import Workbook
   from openpyxl.styles import Font
   from openpyxl.utils import get_column_letter
   wb=Workbook();ws=wb.active;ws.title='合同列表';ws.append(['合同编号','客户名称','金额(元)','签署日期','到期日期','状态','来源','归档方式','经办人','AI风险']);labels={'draft':'草稿','reviewing':'审核中','sent':'已发送(待回传)','active':'已生效','expiring':'即将到期','expired':'已到期','voided':'已作废'}
   items=s.list_contracts(conn,q,user,True)['items']
   for c in items:ws.append([c['contractNo'],c['partyAName'],c['totalAmount'],c['signDate'],c['endDate'],labels.get(c['displayStatus']),{'ours':'我方模板','customer':'客户模板','history':'历史导入'}[c['source']],{'returned':'已回传','not_returned':'未回传','history_import':'历史导入'}.get(c['archiveType'],''),people.get(c['createdBy'],'系统'),{'none':'无','low':'低','mid':'中','high':'高'}[c['maxRiskLevel']]])
   for i,width in enumerate([16,32,14,12,12,14,10,10,10,10],1):ws.column_dimensions[get_column_letter(i)].width=width
   for cell in ws[1]:cell.font=Font(bold=True)
   for row in ws.iter_rows(min_row=2):row[2].number_format='#,##0.00'
   ws.freeze_panes='A2';s.log(conn,uid,'导出合同列表','contract',None,dict(count=len(items)))
   buf=io.BytesIO();wb.save(buf);result=download(buf.getvalue(),'合同列表.xlsx')
  elif parts[0].isdigit():
   id=int(parts[0]);c=s.get(conn,'Contract',id);action=parts[1] if len(parts)>1 else '';t=tables['Contract'];ft=tables['ContractFile']
   if not action:
    if method=='DELETE':s.delete_contract(conn,id,uid);result={'ok':True}
    elif method=='PUT':s.edit(conn,id,b,user);result={'ok':True}
    else:
     it=tables['ContractItem'];items=s.rows(conn,'ContractItem',it.c.contractId==id,order=it.c.sort);result=s.dto(c,items,people.get(c['createdBy'],'系统'));result['draftState']=json.loads(c['draftJson']) if c['draftJson'] else None;result['templateVersionNo']=s.get(conn,'ContractTemplateVersion',c['templateVersionId'])['versionNo'] if c['templateVersionId'] else None;result['ourCompanyName']=s.get(conn,'OurCompany',c['ourCompanyId'])['name'] if c['ourCompanyId'] else None;result['files']=[{k:f[k] for k in ('id','kind','fileName','size','createdAt')} for f in s.rows(conn,'ContractFile',ft.c.contractId==id,order=ft.c.id)];lt=tables['OperationLog'];result['timeline']=[dict(id=l['id'],action=l['action'],by=people.get(l['userId'],'系统'),at=l['createdAt']) for l in s.rows(conn,'OperationLog',lt.c.targetType=='contract',lt.c.targetId==str(id),order=lt.c.id.desc())]
   elif action=='draft':s.save_draft(conn,id,b.get('state',b));result={'ok':True}
   elif action=='transition':result=s.transition(conn,id,b,user)
   elif action=='boss-confirm':
    if type(b.get('confirmed')) is not bool:raise s.ApiError('确认状态无效')
    conn.execute(update(t).where(t.c.id==id).values(bossConfirmed=b['confirmed'],bossConfirmNote=b.get('note') if b['confirmed'] else None))
    if b['confirmed']:s.log(conn,uid,'勾选已和BOSS确认','contract',id)
    result={'ok':True}
   elif action=='files':
    name,data=uploaded();kind=str(b.get('kind') or 'original_customer')
    if kind not in ('original_customer','returned_scan'):raise s.ApiError('文件类型无效')
    f=store.save(conn,name,data,kind,uid,id);s.log(conn,uid,'上传附件','contract',id,dict(fileId=f['id']));result={'id':f['id'],'fileId':f['id']}
   elif action=='text':
    fs=s.rows(conn,'ContractFile',ft.c.contractId==id,ft.c.kind=='original_customer',order=ft.c.id.desc(),limit=1)
    if not fs:raise s.ApiError('还没有上传客户合同',404)
    f=fs[0];ex,_=files.stored_text(conn,store,f);line=next((p['text'] for p in ex['paragraphs'] if p['text'].startswith('甲方')),'')
    def pick(pattern):m=re.search(pattern,line);return m[1].strip() if m else None
    result=dict(fileId=f['id'],fileName=f['fileName'],method=ex['method'],paragraphs=ex['paragraphs'],partyA=dict(name=pick(r'^甲方(?:\(.*?\))?[:：]\s*([^\s,;。]+)'),address=pick(r'(?:地址|住所)[:：]\s*([^\s,;。]+)'),contact=pick(r'联系人[:：]\s*([^\s,;。]+)'),phone=pick(r'(?:电话|手机)[:：]\s*([\d\-×*]+)')))
   elif action=='review':
    started=perf_counter()
    inp,file_id,reused=contract_review_input(conn,rt,id)
    timings={'sourceMs':round((perf_counter()-started)*1000,1),'reused':reused,'modelMs':0}
    result=perform_review(conn,store,uid,(c['partyAName'] or c['contractNo'])+' · '+c['title'],inp,id,file_id,timings,b.get('referenceId'))
   elif action=='reviews':
    rt_=tables['ReviewRecord'];result={'items':[review_view(conn,r['id'],people) for r in s.rows(conn,'ReviewRecord',rt_.c.contractId==id,order=rt_.c.id.desc())]}
   elif action=='check':
    check=s.complete(conn,id);seal=s.get(conn,'CompanySeal',c['sealId']) if c['sealId'] else None;settings=cfg.settings(conn);result={k:check[k] for k in ('errors','warnings')};result.update(sealMatchesParty=bool(seal and seal['companyId']==c['ourCompanyId']),sealCompanyId=seal['companyId'] if seal else None,bossRemind=c['totalAmountCents']>settings['bossRemindAmountCents'],bossRemindAmount=settings['bossRemindAmountCents']/100)
   elif action in ('preview','generate'):
    if action=='generate':
     if c['status']=='voided':raise s.ApiError('合同已作废')
     if 'sealId' in b:
      if b['sealId']:s.get(conn,'CompanySeal',b['sealId'])
      conn.execute(update(t).where(t.c.id==id).values(sealId=b['sealId']))
     check=s.complete(conn,id)
     if check['errors']:raise s.ApiError(check['errors'][0])
    html,c,items,co,seal=files.contract_document(conn,store,id,stamp=q.get('stamp')!='0')
    if action=='preview':result=download(html.encode(),'preview.html','text/html',True)
    else:
     format=b.get('format')
     if format not in ('pdf','xlsx'):raise s.ApiError('格式无效')
     data=files.pdf(html,rt.fonts,rt.node_modules) if format=='pdf' else files.xlsx(c,items,co,seal);f=store.save(conn,f'{c["partyAName"] or "合同"}-{c["contractNo"]}.{format}',data,'sealed_pdf' if format=='pdf' else 'generated_xlsx',uid,id);s.log(conn,uid,'盖章并生成','contract',id,dict(format=format,fileId=f['id']));result={'fileId':f['id'],'fileName':f['fileName']}
   elif action=='send':
    f=s.get(conn,'ContractFile',b.get('fileId'))
    if f['contractId']!=id or f['kind'] not in ('sealed_pdf','generated_xlsx'):raise s.ApiError('请先盖章并生成文件')
    check=s.complete(conn,id)
    if check['errors']:raise s.ApiError(check['errors'][0])
    if c['status'] not in ('draft','reviewing','sent'):raise s.ApiError('当前状态不能发送')
    enabled=bool(os.environ.get('SMTP_HOST'));emailed=False;to=str(b.get('to') or '').strip()
    if to and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',to):raise s.ApiError('客户邮箱格式不正确')
    if to and enabled:
     msg=EmailMessage();msg['To']=to;msg['From']=os.environ.get('SMTP_FROM') or os.environ.get('SMTP_USER');msg['Subject']=c['contractNo']+' 销售合同';msg.set_content(f'您好,附件为{c["partyAName"]}的销售合同({c["contractNo"]}),请查收、盖章后回传。');mt=(mimetypes.guess_type(f['fileName'])[0] or 'application/octet-stream').split('/');msg.add_attachment(store.read(conn,f['storagePath']),maintype=mt[0],subtype=mt[1],filename=f['fileName']);port=int(os.environ.get('SMTP_PORT') or 587)
     cls=smtplib.SMTP_SSL if port==465 else smtplib.SMTP
     with cls(os.environ['SMTP_HOST'],port,timeout=30) as smtp:
      if port!=465:smtp.starttls()
      if os.environ.get('SMTP_USER'):smtp.login(os.environ['SMTP_USER'],os.environ.get('SMTP_PASS',''))
      smtp.send_message(msg)
     emailed=True;s.log(conn,uid,'邮件发送合同','contract',id,dict(to=to))
    result={**s.transition(conn,id,{'action':'mark_sent'},user),'emailed':emailed,'mailEnabled':enabled}
   else:raise s.ApiError('接口不存在',404)
  else:raise s.ApiError('接口不存在',404)
  if _operation:record_result(conn,_operation,result)
 if method=='POST' and len(parts)==3 and parts[0] in ('review','import') and parts[2] in ('decision','confirm','skip'):
  rt.workflows.confirm(parts[0],int(parts[1]),{'action':parts[2],'by':uid},uid)
 for id in deferred:rt.submit(id,uid)
 return result

def install(application,core):
 import threading
 lock=threading.Lock()
 def runtime():
  with lock:
   if getattr(application.state,'contract_runtime',None) is None:
    from .runtime import Runtime
    application.state.contract_runtime=Runtime(core)
   return application.state.contract_runtime
 async def endpoint(request:Request,path:str=''):
  try:
   is_admin=request.url.path.startswith('/api/admin/ai')
   if is_admin:path=path if path.split('/')[0]=='rules' else 'settings'+('/'+path if path else '')
   elif path.strip('/').split('/')[0] in ('settings','rules'):raise s.ApiError('AI 配置已移至管理后台',403)
   token=request.headers.get('Authorization','').removeprefix('Bearer ').strip();user=await run_in_threadpool(actor,core,token,is_admin)
   rt=await run_in_threadpool(runtime)
   b={};upload=None
   if request.method in ('POST','PUT','PATCH'):
    if path!='import' and int(request.headers.get('content-length','0'))>files.MAX_SIZE+1024*1024:raise s.ApiError('文件超过20MB')
    if 'multipart/form-data' in request.headers.get('content-type',''):
     form=await request.form(max_part_size=files.MAX_SIZE+1024);b={k:v for k,v in form.items() if isinstance(v,str)};f=form.get('file')
     if f is not None:
      uploads=[]
      for f in form.getlist('file'):
       if hasattr(f,'read'):uploads.append({'name':f.filename,'data':await f.read(files.MAX_SIZE+1)});await f.close()
      if uploads:upload={**uploads[0],'all':uploads}
    else:
     data=await request.body()
     if len(data)>1024*1024:raise s.ApiError('请求内容过大')
     b=json.loads(data) if data else {}
   if request.method=='GET' and path in ('sync','rules/sync','','dashboard','badges'):
    from .cache_versions import read_page
    result=await run_in_threadpool(read_page,rt,user,path,dict(request.query_params),request.headers)
   elif request.method=='GET' and path=='import/status':
    def status():
     from .cache_versions import import_status
     with rt.account(user['id']) as conn:return import_status(conn,request.query_params)
    result=await run_in_threadpool(status)
   else:result=await run_in_threadpool(run,rt,user,request.method,path,dict(request.query_params),b,upload)
   return result if isinstance(result,Response) else JSONResponse(jsonable_encoder(result,custom_encoder={datetime:lambda value:(value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()}))
  except s.ApiError as e:return JSONResponse({'error':e.message},status_code=e.status)
  except FileNotFoundError:return JSONResponse({'error':'文件不存在'},status_code=404)
  except ValidationError as e:return JSONResponse({'error':e.errors()[0]['msg']},status_code=400)
  except (ValueError,TypeError,KeyError,IntegrityError):return JSONResponse({'error':'参数不正确或记录重复'},status_code=400)
  except AiError as e:return JSONResponse({'error':str(e),'aiFailed':True},status_code=502)
 application.add_api_route('/api/contracts',endpoint,methods=['GET','POST'])
 application.add_api_route('/api/contracts/{path:path}',endpoint,methods=['GET','POST','PUT','PATCH','DELETE'])

 application.add_api_route('/api/admin/ai',endpoint,methods=['GET','PUT'])
 application.add_api_route('/api/admin/ai/{path:path}',endpoint,methods=['GET','POST','PUT','PATCH'])
