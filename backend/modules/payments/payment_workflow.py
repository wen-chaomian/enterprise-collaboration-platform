"""Shared payment lifecycle for purchase, finance and cashier workspaces."""
import json
import hashlib
from datetime import date
from core import concurrency
from core import numeric_values
import re
from decimal import Decimal

ROLES = {'purchase', 'finance', 'cashier', 'admin'}
INVOICES = {'none', 'pending', 'issued'}

def initialize(conn):
    columns = {r['name'] for r in conn.execute('PRAGMA table_info(payment_requests)')}
    for name in ('scheduled_date', 'payer_snapshot', 'deleted_at', 'deleted_by', 'application_note', 'receipt_text', 'order_date'):
        if name not in columns:
            conn.execute(f"ALTER TABLE payment_requests ADD COLUMN {name} TEXT DEFAULT ''")

def authorize(user):
    if user['role'] not in ROLES:
        raise PermissionError('当前账号无权访问付款工作台')

def visible(user, row):
    authorize(user)
    if row['deleted_at'] and user['role'] not in ('finance','admin'):
        raise PermissionError('该付款申请已删除')
    if user['role'] == 'purchase' and row['applicant_account'] != user['account']:
        raise PermissionError('只能查看本人的付款申请')
    if user['role'] == 'cashier' and row['status'] not in ('approved', 'paid', 'returned'):
        raise PermissionError('仅能查看已排款及出纳处理记录')

def invoice(value):
    aliases={'unmarked':'pending','waiting':'pending','received':'issued','verified':'issued','no_invoice':'none'}
    value=aliases.get(value,value)
    if value not in INVOICES: raise ValueError('开票状态不正确')
    return value

def order_date(row):
    return row['order_date'] or row['created_at'][:10]


def public(app, row):
    result=app.payment_public(row)
    result['order_date']=order_date(row)
    result['invoice_status']=invoice(result['invoice_status'])
    if result['request_type'] in ('供应商订金','供应商订单'): result['request_type']='供应商货款'
    # Legacy unscheduled approvals still need a payer selected in the review form.
    if result['status']=='scheduled': result['status']='pending'
    return result

def list_scope(user, trash=False):
    authorize(user)
    if trash and user['role'] not in ('finance','admin'):
        raise PermissionError('仅财务可以查看回收站')
    where="COALESCE(deleted_at,'')"+ ("!=''" if trash else "=''")
    args=[]
    if user['role']=='purchase': where+=' AND applicant_account=?';args=[user['account']]
    elif user['role']=='cashier': where+=" AND status IN ('approved','paid','returned')"
    return where,args

def listing(app, user, trash=False):
    where,args=list_scope(user,trash)
    with app.db() as conn:
        rows=conn.execute('SELECT * FROM payment_requests WHERE '+where+' ORDER BY created_at DESC,id DESC',args).fetchall()
        types={r['id']:r['supplier_type'] for r in conn.execute('SELECT id,supplier_type FROM payment_suppliers')}
    return [{**public(app,r), 'supplier_type': types.get(r['supplier_id'], '')} for r in rows]

def sync_revision(conn, user):
    """Only visible row versions; never read attachment payloads to detect changes."""
    authorize(user)
    where, args = '', ()
    if user['role'] == 'purchase':
        where, args = ' WHERE applicant_account=?', (user['account'],)
    elif user['role'] == 'cashier':
        where = " WHERE status IN ('approved','paid','returned')"
    versions = [user['id'], user['role'], [tuple(r) for r in conn.execute(
        'SELECT id,row_revision FROM payment_requests'+where+' ORDER BY id', args)]]
    for table in ('payment_suppliers', 'supplier_accounts', 'company_entities'):
        versions.append([tuple(r) for r in conn.execute(f'SELECT id,row_revision FROM {table} ORDER BY id')])
    return hashlib.sha256(json.dumps(versions).encode()).hexdigest()


def day(value, required=False):
    value=str(value or '').strip()
    if not value and not required:return ''
    try:return date.fromisoformat(value).isoformat()
    except ValueError:raise ValueError('请填写正确的日期')

def payment_amount(value):
    text=str(value).strip()
    if not re.fullmatch(r'[0-9]{1,9}(?:\.[0-9]{1,2})?',text) or Decimal(text)<=0:
        raise ValueError('付款金额须大于0，最多9位整数和2位小数')
    return Decimal(text)

def application(app,conn,data,applicant_role,existing=None):
    amount=payment_amount(data.get('amount',0))
    attachments=json.loads(existing['attachments'] or '[]') if existing is not None else app.clean_attachments(data.get('attachments',[]),False,'付款凭证')
    if applicant_role!='finance' and not attachments: raise ValueError('请上传付款凭证')
    purpose=str(data.get('purpose','')).strip()
    sid=str(data.get('supplierId','')).strip();aid=str(data.get('supplierAccountId','')).strip()
    supplier=conn.execute("SELECT * FROM payment_suppliers WHERE id=? AND enabled=1 AND deleted_at=''",(sid,)).fetchone()
    account=conn.execute("SELECT * FROM supplier_accounts WHERE id=? AND supplier_id=? AND enabled=1 AND deleted_at=''",(aid,sid)).fetchone()
    same_payee = existing is not None and sid == existing['supplier_id'] and aid == existing['supplier_account_id']
    if same_payee:
        supplier = supplier or {'name': existing['payee_name']}
        account = account or {}
    if not supplier or (not account and not same_payee):raise ValueError('请选择有效的供应商和收款账户')
    if not purpose:raise ValueError('请填写付款用途')
    kind=str(data.get('requestType','采购付款'))
    if kind in ('供应商订金','供应商订单'): kind='供应商货款'
    if kind not in ('采购付款','供应商货款','物流付款','其他付款'):raise ValueError('申请类型不正确')
    company_id=str(data.get('companyEntityId','')).strip()
    company=None
    if company_id:
        company=conn.execute('SELECT * FROM company_entities WHERE id=? AND enabled=1 AND after_sales_enabled=1',(company_id,)).fetchone()
        if not company and not (existing is not None and company_id==existing['company_entity_id']):raise ValueError('请选择有效的付款单位')
    inv=invoice(data.get('invoiceStatus',existing['invoice_status'] if existing is not None else 'pending'))
    return dict(application_note=str(data.get('applicationNote') or '').strip(),receipt_text=str(data.get('receiptText', existing['receipt_text'] if existing is not None else '') or '').strip(),company_entity_id=company_id,payer_snapshot=existing['payer_snapshot'] if existing is not None and company_id==existing['company_entity_id'] else (' / '.join(company[k] or '' for k in ('name','bank_name','bank_account')) if company else ''),amount=float(amount),purpose=purpose,request_type=kind,supplier_id=sid,supplier_account_id=aid,
        payee_name=existing['payee_name'] if same_payee else supplier['name'],payee_account_info=existing['payee_account_info'] if same_payee else ' / '.join(account[k] or '' for k in ('account_name','bank_name','bank_branch','account_no')),
        expected_date=day(data.get('expectedDate')),invoice_status=inv,invoice_required=int(inv!='none'),
        attachments=json.dumps(attachments,ensure_ascii=False))

def save(app,user,data,ident=None,expected='',key=''):
    authorize(user)
    tm=app.now()
    with app.db() as conn:
        conn.execute('BEGIN IMMEDIATE');concurrency.actor(conn,user)
        if ident is None:
            if user['role'] not in ('purchase','finance','admin'):raise PermissionError('当前账号不能申请付款')
            old=concurrency.replay(conn,user,key,'/api/payment-requests',data)
            if old:return public(app,concurrency.replay_row(conn,'payment_requests',old))
            fields=application(app,conn,data,user['role']);ident=app.make_id('PAY')
            fields.update(id=ident,request_no='FK'+app.beijing_now().strftime('%Y%m%d%H%M%S')+ident[-8:],status='pending',
                applicant_account=user['account'],applicant_name=user['name'],applicant_role=user['role'],created_at=tm,updated_at=tm)
            logs=[dict(time=tm,operator=user['name'],account=user['account'],action='submit',text='提交付款申请，等待财务审核')]
            fields['order_date']=tm[:10]
            if 'orderDate' in data and user['role']=='finance':
                fields['order_date']=day(data['orderDate'],required=True)
            fields['logs']=json.dumps(logs,ensure_ascii=False)
            conn.execute(f"INSERT INTO payment_requests({','.join(fields)}) VALUES({','.join('?' for _ in fields)})",tuple(fields.values()))
            concurrency.remember(conn,user,key,'/api/payment-requests',data,ident)
        else:
            row=conn.execute('SELECT * FROM payment_requests WHERE id=?',(ident,)).fetchone()
            if not row:raise ValueError('付款申请不存在')
            visible(user,row);concurrency.check(row,expected)
            action=data.get('action');fields={};note=str(data.get('note','')).strip()
            finance=user['role'] in ('finance','admin')
            if row['deleted_at'] and action!='restore':raise ValueError('订单已在回收站，请先恢复')
            if action=='delete':
                if user['role']=='cashier':raise PermissionError('出纳不能删除付款申请')
                if row['status']=='paid' or row['paid_at']:raise ValueError('已付款订单不能删除')
                fields.update(deleted_at=tm,deleted_by=user['account']);text='删除付款申请，移入财务回收站'
            elif action=='restore':
                if not finance:raise PermissionError('仅财务可以恢复订单')
                if not row['deleted_at']:raise ValueError('订单不在回收站')
                fields.update(deleted_at='',deleted_by='');text='从回收站恢复付款申请'
            elif action=='edit':
                paid = row['status']=='paid' or bool(row['paid_at'])
                if paid and not finance:raise PermissionError('仅财务可以修改已付款订单')
                fields=application(app,conn,data,row['applicant_role'],existing=row if paid else None)
                if paid:
                    fields['attachments']=row['attachments']
                    text='修改已付款订单，保留原付款状态及凭证'
                else:
                    fields.update(status='pending',finance_account='',finance_name='',finance_note='',reviewed_at='',cashier_account='',cashier_name='',cashier_note='',scheduled_date='')
                    text='修改付款申请，重新提交财务审核'
            elif action=='resubmit':
                if row['status']!='rejected' or row['applicant_account']!=user['account']:raise PermissionError('只能重新提交本人已退回的申请')
                fields=application(app,conn,data,row['applicant_role']);fields.update(status='pending',finance_note='',cashier_note='',scheduled_date='')
                text='修改申请并重新提交审核'
            elif action=='review':
                if not finance:raise PermissionError('仅财务可以审核')
                if row['status'] not in ('pending','returned','scheduled'):raise ValueError('当前状态不能审核')
                decision=data.get('decision')
                if decision not in ('approved','rejected'):raise ValueError('审核结果不正确')
                if decision=='rejected' and not note:raise ValueError('请填写退回原因')
                fields.update(status=decision,finance_account=user['account'],finance_name=user['name'],finance_note=note,reviewed_at=tm,scheduled_date='')
                if decision=='approved':
                    company=conn.execute('SELECT * FROM company_entities WHERE id=? AND enabled=1 AND after_sales_enabled=1',(data.get('companyEntityId',''),)).fetchone()
                    if not company or not company['bank_account']:raise ValueError('请选择已填写付款账户的付款方单位')
                    fields.update(company_entity_id=company['id'],payer_snapshot=' / '.join(company[k] or '' for k in ('name','bank_name','bank_account')))
                text='审核通过，等待出纳付款' if decision=='approved' else '退回申请：'+note
            elif action in ('pay','return'):
                if user['role'] not in ('cashier','admin'):raise PermissionError('仅出纳可以处理付款')
                if row['status']!='approved':raise ValueError('仅待付款申请可处理，不能重复付款')
                if action=='return':
                    if not note:raise ValueError('请填写退回原因')
                    fields.update(status='returned',cashier_note=note);text='出纳退回财务：'+note
                else:
                    reference=str(data.get('paymentReference','')).strip()
                    proof=app.clean_attachments(data.get('paymentProof',[]),False,'付款凭证')
                    if not proof:raise ValueError('请上传付款凭证')
                    fields.update(status='paid',payment_reference=reference,payment_proof=json.dumps(proof,ensure_ascii=False),paid_at=tm,cashier_note=note)
                    text='出纳确认已付款'
                fields.update(cashier_account=user['account'],cashier_name=user['name'])
            elif action=='invoice':
                if not finance and not (user['role']=='purchase' and row['applicant_account']==user['account']):raise PermissionError('当前账号不能修改发票')
                inv=invoice(data.get('invoiceStatus'))
                fields.update(invoice_status=inv,invoice_required=int(inv!='none'),invoice_no=str(data.get('invoiceNo','')).strip())
                text='更新开票状态：'+{'none':'无需开票','pending':'未开票','issued':'已开票'}[inv]
            else:raise ValueError('操作不正确')
            if action in ('edit','resubmit') and user['role']=='finance' and 'orderDate' in data:
                new_date=day(data['orderDate'],required=True)
                if new_date!=order_date(row):
                    fields['order_date']=new_date
                    text+=f'，订单日期由 {order_date(row)} 改为 {new_date}'
            logs=json.loads(row['logs'] or '[]')
            logs.append(dict(time=tm,operator=user['name'],account=user['account'],action=action,text=text,
                changes={k:{'before':row[k],'after':v} for k,v in fields.items() if row[k]!=v and k not in ('attachments','payment_proof')}))
            fields.update(logs=json.dumps(logs,ensure_ascii=False),updated_at=tm)
            conn.execute('UPDATE payment_requests SET '+','.join(k+'=?' for k in fields)+' WHERE id=?',(*fields.values(),ident))
        return public(app,conn.execute('SELECT * FROM payment_requests WHERE id=?',(ident,)).fetchone())
