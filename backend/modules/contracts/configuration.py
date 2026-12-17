"""Original workbench-owned shared settings; platform service role is the boundary."""
import os,json,secrets,base64,hashlib
from pathlib import Path
from sqlalchemy import select,update,delete,func
from cryptography.fernet import Fernet
from .storage import tables
from .service import rows,get,put,log,ApiError
from .validation import CompanyInput,RuleInput
from .pricing import cents
from .ai import Provider
from . import files

def cipher(root):
 key=os.environ.get('PLATFORM_CONTRACT_KEY','').strip()
 if not key:raise ApiError('服务器未配置合同加密主密钥')
 try:return Fernet(key.encode())
 except ValueError:raise ApiError('服务器合同加密主密钥格式无效')

def settings(conn):
 t=tables['ContractSettings'];found=rows(conn,'ContractSettings',t.c.id==1)
 if not found:put(conn,'ContractSettings',{'id':1,'confidenceThreshold':.8})
 return get(conn,'ContractSettings',1)
def settings_view(conn):
 s=settings(conn);return dict(aiProvider=s['aiProvider'],aiBaseUrl=s['aiBaseUrl'],aiModel=s['aiModel'],aiApiKeyMasked='********' if s['aiApiKeyEncrypted'] else '',confidenceThreshold=s['confidenceThreshold'],bossRemindAmount=s['bossRemindAmountCents']/100)
def save_settings(conn,root,data,uid):
 from urllib.parse import urlparse
 if data.get('aiProvider') not in ('mock','openai-compatible'):raise ApiError('AI服务类型无效')
 url=str(data.get('aiBaseUrl') or '').strip()
 if url and (urlparse(url).scheme not in ('http','https') or not urlparse(url).netloc):raise ApiError('接口地址格式不正确')
 threshold=data.get('confidenceThreshold');amount=data.get('bossRemindAmount')
 if not isinstance(threshold,(float,int)) or not .5<=threshold<=.99 or not isinstance(amount,(float,int)) or amount<0:raise ApiError('设置参数不正确')
 model=str(data.get('aiModel') or '').strip();key=str(data.get('aiApiKey') or '').strip()
 if len(model)>100 or len(key)>500:raise ApiError('设置内容过长')
 settings(conn);values=dict(aiProvider=data['aiProvider'],aiBaseUrl=url or None,aiModel=model or None,confidenceThreshold=threshold,bossRemindAmountCents=cents(amount))
 if key:values['aiApiKeyEncrypted']=cipher(root).encrypt(key.encode()).decode()
 t=tables['ContractSettings'];conn.execute(update(t).where(t.c.id==1).values(**values));log(conn,uid,'修改AI设置','settings',1,dict(provider=data['aiProvider'],keyChanged=bool(key)));return settings_view(conn)
def provider(conn,root):
 s=settings(conn);kind=s['aiProvider'] if s['aiProvider']!='mock' else os.environ.get('AI_PROVIDER','mock')
 key=cipher(root).decrypt(s['aiApiKeyEncrypted'].encode()).decode() if s['aiApiKeyEncrypted'] else os.environ.get('AI_API_KEY','')
 return Provider(kind,s['aiBaseUrl'] or os.environ.get('AI_BASE_URL',''),key,s['aiModel'] or os.environ.get('AI_MODEL',''))

def companies(conn):
 t=tables['OurCompany'];seal=tables['CompanySeal'];result=rows(conn,'OurCompany')
 result.sort(key=lambda x:(not x['isDefault'],x['id']))
 for c in result:c['seals']=[{k:s[k] for k in ('id','name','enabled')} for s in rows(conn,'CompanySeal',seal.c.companyId==c['id'])]
 return {'items':result}
def save_company(conn,data,uid,id=None):
 creating=id is None;values=CompanyInput.model_validate(data).model_dump(exclude_unset=True);t=tables['OurCompany']
 if id:get(conn,'OurCompany',id)
 if values.get('isDefault'):conn.execute(update(t).values(isDefault=False))
 if id:conn.execute(update(t).where(t.c.id==id).values(**values))
 else:id=put(conn,'OurCompany',values)
 log(conn,uid,'新增签约公司' if creating else '修改公司信息','company',id,dict(name=values['name']));return get(conn,'OurCompany',id)
def seal_upload(conn,store,company_id,name,filename,data,uid):
 get(conn,'OurCompany',company_id)
 if len(data)>2*1024*1024:raise ApiError('印章图片不能超过 2MB')
 files.validate(filename,data,['png']);path=store.put(conn,'seals/'+secrets.token_hex(8)+'.png',data);id=put(conn,'CompanySeal',dict(companyId=company_id,name=(name or '合同专用章')[:50],imagePath=path));log(conn,uid,'上传公章','company',company_id,dict(sealId=id));return get(conn,'CompanySeal',id)
def delete_seal(conn,store,id,uid):
 s=get(conn,'CompanySeal',id);t=tables['Contract'];count=conn.execute(update(t).where(t.c.sealId==id).values(sealId=None)).rowcount;conn.execute(delete(tables['CompanySeal']).where(tables['CompanySeal'].c.id==id));log(conn,uid,'删除公章','company',s['companyId'],dict(sealId=id,name=s['name'],releasedContracts=count));return {'ok':True,'releasedContracts':count}
def template(conn):
 ts=rows(conn,'ContractTemplate',limit=1)
 if not ts:raise ApiError('请先上传合同模板')
 t=ts[0];v=tables['ContractTemplateVersion'];versions=rows(conn,'ContractTemplateVersion',v.c.templateId==t['id'],order=v.c.versionNo.desc());c=tables['Contract'];count=conn.execute(select(func.count()).select_from(c).where(c.c.templateVersionId!=None)).scalar_one()
 return dict(t,generatedCount=count,versions=[{k:x[k] for k in ('id','versionNo','changeNote','createdAt')} for x in versions])
def upload_template(conn,store,name,data,note,uid):
 if not note.strip():raise ApiError('请填写修改说明')
 files.validate(name,data,['docx']);files.docx_text(data);ts=rows(conn,'ContractTemplate',limit=1)
 tid=ts[0]['id'] if ts else put(conn,'ContractTemplate',dict(name='销售合同'))
 v=tables['ContractTemplateVersion'];last=conn.execute(select(func.max(v.c.versionNo)).where(v.c.templateId==tid)).scalar() or 0
 rel=store.put(conn,'templates/'+secrets.token_hex(8)+'.docx',data);id=put(conn,'ContractTemplateVersion',dict(templateId=tid,versionNo=last+1,filePath=rel,changeNote=note.strip(),createdBy=uid));t=tables['ContractTemplate'];conn.execute(update(t).where(t.c.id==tid).values(currentVersionId=id));log(conn,uid,'模板上传新版本','template',tid,dict(version=last+1,note=note));return dict(id=id,versionNo=last+1)
def save_rule(conn,data,uid,id=None):
 creating=id is None
 values=RuleInput.model_validate(data).model_dump();t=tables['ReviewRule']
 if id:get(conn,'ReviewRule',id);conn.execute(update(t).where(t.c.id==id).values(**values))
 else:values['sort']=(conn.execute(select(func.max(t.c.sort))).scalar() or 0)+1;id=put(conn,'ReviewRule',values)
 log(conn,uid,'新增审核规则' if creating else '编辑审核规则','rule',id,dict(name=values['name']));return get(conn,'ReviewRule',id)


def available_models(conn,root,data):
 from urllib.parse import urlparse
 import httpx
 saved=settings(conn)
 url=str(data.get('aiBaseUrl') or saved['aiBaseUrl'] or '').strip().rstrip('/')
 parsed=urlparse(url)
 if parsed.scheme not in ('http','https') or not parsed.netloc or parsed.username or parsed.password:raise ApiError('请填写有效接口地址')
 key=str(data.get('aiApiKey') or '').strip()
 if not key:
  if url!=str(saved['aiBaseUrl'] or '').strip().rstrip('/'):raise ApiError('接口地址已变更，请重新输入密钥')
  if saved['aiApiKeyEncrypted']:key=cipher(root).decrypt(saved['aiApiKeyEncrypted'].encode()).decode()
 if not key:raise ApiError('请填写接口密钥')
 try:
  with httpx.Client(timeout=15,follow_redirects=False) as client:
   response=client.get(url+'/models',headers={'Authorization':'Bearer '+key})
  if response.status_code in (401,403):raise ApiError('密钥无效或没有读取模型的权限，可手填模型')
  if not response.is_success:raise ApiError('该接口无法获取模型列表，请手填模型')
  payload=response.json()
  values=payload.get('data') if isinstance(payload,dict) else None
  if not isinstance(values,list):raise ApiError('模型列表格式不支持，请手填模型')
  models=list(dict.fromkeys(x['id'].strip() for x in values if isinstance(x,dict) and isinstance(x.get('id'),str) and x['id'].strip()))
  return {'models':models}
 except (httpx.HTTPError,ValueError):raise ApiError('获取模型失败，请检查地址和网络，或手填模型')
