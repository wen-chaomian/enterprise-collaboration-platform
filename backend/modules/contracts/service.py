"""Contract lifecycle and pricing ported from the original service.ts."""
import calendar,json,re
from datetime import datetime,date,time,timedelta,timezone
from sqlalchemy import select,insert,update,delete,func,or_,and_
from .storage import tables,now
from .pricing import calc_totals,special_invoice,unit_from_total,cents,chinese_upper
from .validation import ContractInput

BEIJING = timezone(timedelta(hours=8))


class ApiError(Exception):
    def __init__(self,message,status=400):self.message=message;self.status=status;super().__init__(message)

def get(conn,model,id):
    t=tables[model];row=conn.execute(select(*[c.label(c.key) for c in t.c]).where(t.c.id==id)).mappings().first()
    if row is None:raise ApiError('记录不存在',404)
    return dict(row)

def rows(conn,model,*conditions,order=None,limit=None):
    t=tables[model];q=select(*[c.label(c.key) for c in t.c]).where(*conditions)
    if order is not None:q=q.order_by(order)
    if limit is not None:q=q.limit(limit)
    return [dict(x) for x in conn.execute(q).mappings()]

def put(conn,model,values):
    result=conn.execute(insert(tables[model]).values(**values))
    return result.inserted_primary_key[0]

def log(conn,uid,action,kind=None,id=None,detail=None):
    put(conn,'OperationLog',dict(userId=uid,action=action,targetType=kind,targetId=str(id) if id is not None else None,detailJson=json.dumps(detail,ensure_ascii=False) if detail is not None else None))

def date_value(v):
    if not v:return None
    if isinstance(v,datetime):return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v
    if isinstance(v,str):v=date.fromisoformat(v[:10])
    return datetime.combine(v,time(),timezone.utc)

def year_after(v,years=1):
    y=v.year+years
    return v.replace(year=y,day=min(v.day,calendar.monthrange(y,v.month)[1]))

def number(conn,year=None):
    year=year or now().year;t=tables['ContractSequence']
    # Atomic upsert preserves the original yearly sequence under concurrency.
    from sqlalchemy.dialects.postgresql import insert as upsert
    q=upsert(t).values(year=year,last=1).on_conflict_do_update(index_elements=[t.c.year],set_={'last':t.c.last+1}).returning(t.c.last)
    return f'HT-{year}-{conn.execute(q).scalar_one():04d}'

def resolve_number(conn,want,self_id=None):
    if not want:return number(conn)
    t=tables['Contract'];q=select(t.c.id).where(t.c.contractNo==want)
    if self_id:q=q.where(t.c.id!=self_id)
    if conn.execute(q).first():raise ApiError('合同编号已存在,请换一个')
    return want

SCALARS=('title','partyAName','partyACreditCode','partyAAddress','partyAContact','partyAPhone','partyAEmail','partyABank','partyAAccount','customerId','ourCompanyId','sealId','invoiceType','payMethod','productRemark','deliveryTime','deliveryAddress','disputeParty')
def scalar(data):
    out={k:data[k] for k in SCALARS if k in data}
    out.update({k:date_value(data[k]) for k in ('signDate','startDate','endDate') if k in data})
    return out

def default_seal(conn,company_id):
    t=tables['CompanySeal'];r=conn.execute(select(t.c.id).where(t.c.companyId==company_id,t.c.enabled==True).order_by(t.c.id).limit(1)).first()
    return r[0] if r else None

def build_items(items,invoice,price_mode,already_cents=False):
    special=special_invoice(invoice);mode=(price_mode or 'incl') if special else None
    src=[]
    for it in items:
        x=dict(it)
        if not already_cents:x.update(unitPriceCents=cents(x.get('unitPrice',0)),fixedTotalCents=cents(x['lineTotal']) if x.get('lineTotal') is not None else None)
        src.append(x)
    totals=calc_totals(src,mode,special);out=[]
    for i,x in enumerate(src):
        unit=unit_from_total(x['fixedTotalCents'],x['quantity'],mode,special) if x.get('fixedTotalCents') is not None else x['unitPriceCents']
        out.append({**{k:x.get(k) for k in ('brand','productName','model','spec','unit','quantity','fixedTotalCents')},'sort':i,'unitPriceCents':unit,'amountCents':totals['rows'][i]['amountCents'],'taxCents':totals['rows'][i]['taxCents']})
    return out,totals['total'],mode

def remember_names(conn,items):
    t=tables['ProductName']
    for name in {x['productName'].strip() for x in items if x.get('productName','').strip()}:
        old=conn.execute(select(t.c.id).where(t.c.name==name)).first()
        if old:conn.execute(update(t).where(t.c.id==old[0]).values(lastUsedAt=now()))
        else:put(conn,'ProductName',dict(name=name))

def create(conn,payload,user):
    data=ContractInput.model_validate(payload).model_dump(exclude_unset=True);source=data.get('source') or 'ours'
    co=tables['OurCompany'];company=get(conn,'OurCompany',data['ourCompanyId']) if data.get('ourCompanyId') else next(iter(rows(conn,'OurCompany',co.c.isDefault==True,co.c.enabled==True,limit=1)),None)
    tv=tables['ContractTemplateVersion'];versions=rows(conn,'ContractTemplateVersion',order=tv.c.versionNo.desc(),limit=1) if source=='ours' else []
    items,total,mode=build_items(data.get('items') or [],data.get('invoiceType'),data.get('priceMode'))
    sign=date_value(data.get('signDate'));cid=company['id'] if company else None
    values={**scalar(data),'contractNo':resolve_number(conn,data.get('contractNo')),'source':source,'status':'draft','title':data.get('title') or '销售合同','partyAName':data.get('partyAName') or '', 'ourCompanyId':cid,'sealId':data.get('sealId') if data.get('sealId') is not None else default_seal(conn,cid),'priceMode':mode,'disputeParty':data.get('disputeParty') or ('supplier' if source=='ours' else None),'templateVersionId':versions[0]['id'] if versions else None,'totalAmountCents':total,'amountInWords':chinese_upper(total) if total else None,'signDate':sign,'startDate':date_value(data.get('startDate')) or sign,'endDate':date_value(data.get('endDate')) or (year_after(sign) if sign else None),'createdBy':user['id']}
    ident=put(conn,'Contract',values)
    for item in items:put(conn,'ContractItem',dict(item,contractId=ident))
    remember_names(conn,items);log(conn,user['id'],'创建合同','contract',ident,dict(contractNo=values['contractNo'],source=source))
    return get(conn,'Contract',ident)

def edit(conn,id,payload,user):
    data=ContractInput.model_validate(payload).model_dump(exclude_unset=True);cur=get(conn,'Contract',id)
    if cur['status'] not in ('draft','reviewing'):raise ApiError('只有草稿状态的合同可以编辑')
    values=scalar(data)
    if data.get('ourCompanyId') and data['ourCompanyId']!=cur['ourCompanyId']:
        get(conn,'OurCompany',data['ourCompanyId'])
        if 'sealId' not in data:values['sealId']=default_seal(conn,data['ourCompanyId'])
    if 'contractNo' in data:
        if data['contractNo'] is None:
            if not re.fullmatch(r'HT-\d{4}-\d{4}',cur['contractNo']):values['contractNo']=number(conn)
        elif data['contractNo']!=cur['contractNo']:values['contractNo']=resolve_number(conn,data['contractNo'],id)
    if any(k in data for k in ('items','invoiceType','priceMode')):
        t=tables['ContractItem'];existing=rows(conn,'ContractItem',t.c.contractId==id,order=t.c.sort)
        items,total,mode=build_items(data['items'] if 'items' in data else existing,data.get('invoiceType',cur['invoiceType']),data.get('priceMode',cur['priceMode']),'items' not in data)
        conn.execute(delete(t).where(t.c.contractId==id))
        for item in items:put(conn,'ContractItem',dict(item,contractId=id))
        values.update(totalAmountCents=total,amountInWords=chinese_upper(total) if total else None,priceMode=mode)
    conn.execute(update(tables['Contract']).where(tables['Contract'].c.id==id).values(**values))
    if 'items' in data:remember_names(conn,data['items'])
    log(conn,user['id'],'编辑合同信息','contract',id,dict(contractNo=cur['contractNo']))

def delete_contract(conn,contract_id,user_id):
    from .storage import assets
    contract=tables['Contract']
    file=tables['ContractFile']
    task=tables['ImportTask']
    review=tables['ReviewRecord']
    contract_no=conn.execute(select(contract.c.contractNo).where(contract.c.id==contract_id).with_for_update()).scalar_one_or_none()
    if contract_no is None:
        raise ApiError('合同不存在',404)

    conn.execute(delete(review).where(review.c.contractId==contract_id))
    conn.execute(update(task).where(task.c.duplicateContractId==contract_id).values(duplicateContractId=None))
    conn.execute(update(task).where(task.c.contractId==contract_id).values(contractId=None))
    # Import tasks and independent reviews retain their source documents.
    owned_files=delete(file).where(
        file.c.contractId==contract_id,
        ~select(task.c.id).where(task.c.fileId==file.c.id).exists(),
        ~select(review.c.id).where(review.c.fileId==file.c.id).exists(),
    )
    paths=conn.execute(owned_files.returning(file.c.storagePath)).scalars().all()
    if paths:
        conn.execute(delete(assets).where(assets.c.path.in_(paths),
            ~select(file.c.id).where(file.c.storagePath==assets.c.path).exists()))
    conn.execute(delete(contract).where(contract.c.id==contract_id))
    log(conn,user_id,'删除合同','contract',contract_id,dict(contractNo=contract_no))

def save_draft(conn,id,state):
    cur=get(conn,'Contract',id)
    if cur['status'] not in ('draft','reviewing'):raise ApiError('合同已不是草稿')
    conn.execute(update(tables['Contract']).where(tables['Contract'].c.id==id).values(draftJson=json.dumps(state,ensure_ascii=False)))

def complete(conn,id):
    c=get(conn,'Contract',id);it=tables['ContractItem'];items=rows(conn,'ContractItem',it.c.contractId==id,order=it.c.sort);errors=[];warnings=[]
    if not c['partyAName'].strip():errors.append('请填写甲方公司名称')
    if not c['ourCompanyId']:errors.append('请选择乙方签约公司')
    if not c['signDate']:errors.append('请填写签署日期')
    if not items:errors.append('请至少填写一行产品')
    for i,item in enumerate(items,1):
        if not item['productName'].strip():errors.append(f'第 {i} 行产品名称不能为空')
        if item['quantity']<=0:errors.append(f'第 {i} 行数量须大于 0')
    if c['partyACreditCode'] and not re.fullmatch(r'[0-9A-Z]{18}',re.sub(r'\s','',c['partyACreditCode'])):warnings.append('甲方统一社会信用代码应为 18 位')
    return dict(errors=errors,warnings=warnings,contract=c)

def upsert_customer(conn,c):
    mapping={'name':'partyAName','creditCode':'partyACreditCode','address':'partyAAddress','contact':'partyAContact','phone':'partyAPhone','email':'partyAEmail','bankName':'partyABank','bankAccount':'partyAAccount'}
    fields={k:c[v] or None for k,v in mapping.items()};t=tables['Customer'];existing=[]
    if fields['creditCode']:existing=rows(conn,'Customer',t.c.creditCode==fields['creditCode'],limit=1)
    if not existing:existing=rows(conn,'Customer',t.c.name==fields['name'],limit=1)
    if existing:
        id=existing[0]['id'];conn.execute(update(t).where(t.c.id==id).values(**{k:v for k,v in fields.items() if v}))
    else:id=put(conn,'Customer',fields)
    conn.execute(update(tables['Contract']).where(tables['Contract'].c.id==c['id']).values(customerId=id))

def transition(conn,id,payload,user):
    cur=get(conn,'Contract',id);action=payload.get('action');values={};warnings=[];detail={'contractNo':cur['contractNo']}
    if cur['status']=='voided':raise ApiError('合同已作废')
    if action=='start_review':
        if cur['status']!='draft' or cur['source']!='customer':raise ApiError('只有客户模板的草稿可以进入审核')
        values['status']='reviewing';label='进入审核'
    elif action in ('mark_sent','archive'):
        if cur['status'] not in ('draft','reviewing','sent'):raise ApiError('当前状态不能'+('发送' if action=='mark_sent' else '归档'))
        check=complete(conn,id);warnings=check['warnings']
        if check['errors']:raise ApiError(check['errors'][0])
        if action=='mark_sent':values['status']='sent';label='发送给客户'
        else:
            kind=payload.get('archiveType')
            if kind not in ('returned','not_returned'):raise ApiError('归档方式无效')
            if kind=='returned':
                file=get(conn,'ContractFile',payload.get('returnedFileId')) if payload.get('returnedFileId') else None
                if not file or file['kind']!='returned_scan' or file['contractId']!=id:raise ApiError('请先上传客户回传件')
            values.update(status='active',archiveType=kind);label='归档';detail['archiveType']=kind;upsert_customer(conn,cur)
    elif action=='attach_returned':
        if cur['status']!='active' or cur['archiveType']!='not_returned':raise ApiError('只有“未回传”的已归档合同可以补传回传件')
        file=get(conn,'ContractFile',payload.get('fileId')) if payload.get('fileId') else None
        if not file or file['kind']!='returned_scan' or file['contractId']!=id:raise ApiError('请先上传回传件')
        values['archiveType']='returned';label='补传回传件'
    elif action=='void':
        reason=str(payload.get('reason') or '').strip()
        if not reason:raise ApiError('请填写作废原因')
        values.update(status='voided',voidedAt=now(),voidReason=reason);label='作废';detail['reason']=reason
    else:raise ApiError('操作无效')
    conn.execute(update(tables['Contract']).where(tables['Contract'].c.id==id).values(**values));log(conn,user['id'],label,'contract',id,detail)
    return {'warnings':warnings}

def derive_status(c,today=None):
    today=today or now().astimezone(BEIJING).date();end=c.get('endDate');end=end.date() if isinstance(end,datetime) else end
    if c['status']!='active' or not end:return c['status']
    return 'expired' if end<today else 'expiring' if end<=today+timedelta(days=30) else 'active'

def dto(c,items=None,creator=None,*,today=None):
    out={k:v for k,v in c.items() if k not in ('totalAmountCents','draftJson')}
    out.update(totalAmount=c['totalAmountCents']/100,displayStatus=derive_status(c,today),createdByName=creator)
    for key in ('signDate','startDate','endDate'):out[key]=c[key].strftime('%Y-%m-%d') if c.get(key) else None
    out['taxSummary']=None
    if items is not None:
        special=special_invoice(c['invoiceType']);tax=calc_totals(items,c['priceMode'] or ('incl' if special else None),special)
        if special:out['taxSummary']=dict(net=tax['amount']/100,tax=tax['tax']/100,total=tax['total']/100,split=tax['split'])
        out['items']=[{**{k:x.get(k) for k in ('id','brand','productName','model','spec','unit','quantity')},'unitPrice':x['unitPriceCents']/100,'enteredTotal':x['fixedTotalCents']/100 if x['fixedTotalCents'] is not None else None,'amount':x['amountCents']/100,'tax':x['taxCents']/100,'lineTotal':(x['amountCents']+x['taxCents'])/100} for x in items]
    return out

def list_contracts(conn,q,user,all_rows=False):
    t=tables['Contract'];where=[];today=date_value(now().astimezone(BEIJING).date());limit=today+timedelta(days=30)
    if q.get('keyword'):where.append(or_(t.c.contractNo.contains(q['keyword']),t.c.partyAName.contains(q['keyword'])))
    if q.get('source'):where.append(t.c.source==q['source'])
    status=q.get('status')
    if status=='active':where.extend([t.c.status=='active',or_(t.c.endDate==None,t.c.endDate>limit)])
    elif status=='expiring':where.extend([t.c.status=='active',t.c.endDate>=today,t.c.endDate<=limit])
    elif status=='expired':where.extend([t.c.status=='active',t.c.endDate<today])
    elif status:where.append(t.c.status==status)
    band=q.get('amount');minimum=100000 if band=='mid' else cents(q['amountMin']) if q.get('amountMin') is not None else None
    maximum=99999 if band=='lt1000' else 500000 if band=='mid' else cents(q['amountMax']) if q.get('amountMax') is not None else None
    if band=='gt5000':minimum=500001
    if minimum is not None:where.append(t.c.totalAmountCents>=minimum)
    if maximum is not None:where.append(t.c.totalAmountCents<=maximum)
    if q.get('signFrom'):where.append(t.c.signDate>=date_value(q['signFrom']))
    if q.get('signTo'):where.append(t.c.signDate<=date_value(q['signTo']))
    if q.get('risk'):where.append(t.c.maxRiskLevel!='none' if q['risk']=='any' else t.c.maxRiskLevel=='none')
    page=max(1,int(q.get('page',1)));query=select(*[c.label(c.key) for c in t.c]).where(*where).order_by(t.c.id.desc())
    total=conn.execute(select(func.count()).select_from(t).where(*where)).scalar_one()
    if not all_rows:query=query.offset((page-1)*20).limit(20)
    return dict(total=total,page=page,pageSize=20,items=[dto(dict(c),today=today.date()) for c in conn.execute(query).mappings()])
