"""Authorized payment and supplier XLSX exports in the current list order."""
import base64
from decimal import Decimal
from shared.offline_export import workbook, MIME
from shared.export_selection import select
from modules.payments import payment_workflow

PAYMENT_HEADERS=['申请时间','申请单号','申请人','供应商','付款用途','付款单位','付款金额','付款时间','状态','开票状态','发票号码','备注']
SUPPLIER_HEADERS=['类型','编号','供应商','联系人','联系电话','账户名称','收款账号','开户银行','开户支行','公司类型','备注','状态']
WIDTHS={'订单日期':14,'申请时间':24,'申请单号':34,'申请人':18,'供应商':28,'付款用途':32,'付款单位':28,'付款金额':18,'付款时间':24,'状态':14,'开票状态':14,'发票号码':28,'备注':32,'编号':12,'联系人':18,'联系电话':22,'账户名称':28,'开户银行':28,'开户支行':32,'收款账号':30,'收款账户':38}
STATES={'pending':'待审核','rejected':'已退回','approved':'待付款','scheduled':'待审核','returned':'出纳退回','paid':'已付款'}
INVOICES={'none':'无需开票','pending':'未开票','issued':'已开票'}

def export(app,user,data):
    kind=data.get('kind')
    ids=data.get('ids')
    if not isinstance(ids,list):raise ValueError('请提供当前筛选的导出记录')
    values=[]
    with app.db() as conn:
        conn.execute('BEGIN')
        if kind=='payments':
            trash=data.get('trash') is True
            where,args=payment_workflow.list_scope(user,trash)
            finance=user['role']=='finance'
            records=select(conn.execute('SELECT id,created_at,order_date,request_no,applicant_name,payee_name,purpose,payee_account_info,company_entity_id,payer_snapshot,amount,paid_at,status,invoice_status,invoice_no,application_note FROM payment_requests WHERE '+where,args),ids)
            companies={r['id']:r['name'] for r in conn.execute('SELECT id,name FROM company_entities')}
            for r in records:
                values.append([payment_workflow.order_date(r) if finance else r['created_at'],r['request_no'],r['applicant_name'],r['payee_name'],r['purpose'],*([r['payee_account_info'] or ''] if finance else []),r['payer_snapshot'].split(' / ')[0] if r['payer_snapshot'] else companies.get(r['company_entity_id'],''),Decimal(str(r['amount'])).quantize(Decimal('.01')),r['paid_at'] if r['status']=='paid' else '',STATES.get(r['status'],r['status']),INVOICES[payment_workflow.invoice(r['invoice_status'])],r['invoice_no'],r['application_note']])
            title='付款管理'+('回收站' if trash else '');headers=['订单日期',*PAYMENT_HEADERS[1:5],'收款账户',*PAYMENT_HEADERS[5:]] if finance else PAYMENT_HEADERS
        elif kind=='suppliers':
            if user['role'] not in ('finance','purchase','admin'):raise PermissionError('无权导出供应商资料')
            records=select(conn.execute("SELECT id,supplier_type,unit_code,name,contact,phone,notes,enabled FROM payment_suppliers WHERE deleted_at=''"),ids)
            for r in records:
                accounts=conn.execute("SELECT account_name,account_no,bank_name,bank_branch,company_type FROM supplier_accounts WHERE supplier_id=? AND deleted_at='' ORDER BY created_at DESC,rowid DESC",(r['id'],)).fetchall()
                for a in accounts or [None]:
                    values.append([r['supplier_type'] or '—',r['unit_code'],r['name'],r['contact'],r['phone'],*( [a[k] for k in ('account_name','account_no','bank_name','bank_branch','company_type')] if a else ['']*5),r['notes'],'启用' if r['enabled'] else '已停用'])
            title='供应商单位';headers=SUPPLIER_HEADERS
        else:raise ValueError('导出类型不正确')
    content=workbook([(title,headers,values)],WIDTHS,number_format='#,##0.00')
    return {'filename':title+'_'+app.now()[:10]+'.xlsx','mimeType':MIME,'content':base64.b64encode(content).decode(),'recordCount':len(records),'rowCount':len(values)}
