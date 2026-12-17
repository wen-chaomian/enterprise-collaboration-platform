"""Finance-only read projections for offline orders; no write capabilities."""
import base64,json
from decimal import Decimal
from modules.work import finance_tasks
from shared.offline_export import workbook,MIME,product_info,contact_info
from shared.export_selection import select

FIELDS=[('order_date','订单日期'),('local_order_no','订单号'),('company_name','客户公司名/客户名'),('contact','联系渠道'),('contact_snapshot','客户收件信息'),('product','产品记录'),('owner_name','归属客服'),('collection_entity','收款主体'),('total_amount','订单金额（元）'),('status_label','订单状态'),('invoice_label','开票情况'),('payment_method','收款方式'),('payer','付款方'),('refund_amount','退款金额（元）'),('refunded_at','退款时间'),('invoice_type','发票类型'),('invoice_entity','我司开票方'),('invoice_details','客户开票资料'),('notes','备注')]

def authorize(conn,user):
    fresh=conn.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone()
    if not fresh or fresh['role'] not in ('finance','tax') or not fresh['enabled'] or not fresh['approved']:raise PermissionError('仅财务或财税账号可以查看')
    finance_tasks.require(fresh,'offline_orders')

def project(app,raw,companies):
    row=dict(raw);item=app.offline.public(row);billing=item['billing_record']
    name=billing.get('company') or ''
    company=companies.get(row.get('collection_company_id')) or companies.get(name)
    invoice=item['invoice_status'];refunded=item['refunded']
    return dict(product_summary='；'.join(str(p.get('info') or ' '.join(str(p.get(k) or '') for k in ('brand','model'))) for p in item['products']),product_notes='；'.join(str(p.get('notes') or '') for p in item['products'] if p.get('notes')),id=item['id'],order_date=item['order_date'] or item['created_at'][:10],created_at=item['created_at'],updated_at=item['updated_at'],local_order_no=item['local_order_no'],company_name=item['company_name'] or item['contact_name'],contact=contact_info(item),contact_snapshot=item['contact_snapshot'],product=product_info(row),owner_name=item['owner_name'],owner_account=item['owner_account'],collection_entity=company['label'] if company else name,company_id=company['id'] if company else '',total_amount=item['total_amount'],receipt_amount=item['receipt_amount'],record_mode=item['record_mode'],status='refunded' if refunded else 'normal',status_label='已退款' if refunded else '正常',invoice_status=invoice,invoice_label={'none':'无需开票','pending':'未开票','issued':'已开票'}[invoice],payment_method=billing.get('method') or item.get('customer_payment_method') or '',payer=billing.get('payer') or item['company_name'],refunded=refunded,refunded_at=item['refunded_at'],refund_amount=item['refund_amount'] if refunded and item['refund_amount'] not in ('',None) else item['receipt_amount'] if refunded else '',invoice_type=item['invoice_type'],invoice_entity=billing.get('invoiceEntity') or '',invoice_details=billing.get('invoiceDetails') or '',notes=item.get('notes',''))

def handle(app,user,ids=None,export=False):
    with app.db() as conn:
        conn.execute('BEGIN');authorize(conn,user)
        catalog=app.master.company_filters(conn,{'companyMode':'all','companyIds':[]})
        companies={}
        for company in catalog:
            companies[company['id']]=company
            for name in company['aliases']:companies[name]=company
        # Exclude attachments and audit blobs from list/export reads.
        rows=[]
        columns='id,local_order_no,company_name,contact_name,contact_phone,contact_channel,wechat_id,platform_customer_id,shop_name,contact_snapshot,owner_name,owner_account,collection_company_id,total_amount,record_mode,invoice_status,invoice_type,order_date,created_at,updated_at,refunded_at,refund_amount,notes,products,customer_payment_method'
        keys=('company','method','payer','invoiceEntity','invoiceDetails')
        if getattr(conn,'dialect','sqlite')=='postgresql':
            pairs=','.join("'"+k+"',billing_record::jsonb->'"+k+"'" for k in keys)
            billing='json_build_object('+pairs+')::text'
        else:
            pairs=','.join("'"+k+"',json_extract(billing_record,'$."+k+"')" for k in keys)
            billing='json_object('+pairs+')'
        for row in conn.execute('SELECT '+columns+','+billing+' AS billing_record FROM offline_orders ORDER BY updated_at DESC,id DESC'):
            rows.append(project(app,row,companies))
    if not export:return {'items':rows}
    if ids is None:raise ValueError('请选择导出范围')
    rows=select(rows,ids)
    numeric={'total_amount','refund_amount'}
    values=[[('' if row.get(k) in ('',None) else Decimal(str(row[k]))) if k in numeric else row.get(k,'') for k,_ in FIELDS] for row in rows]
    return {'filename':'财务线下订单_'+app.now()[:10]+'.xlsx','mimeType':MIME,'content':base64.b64encode(workbook([('线下订单',[label for _,label in FIELDS],values)])).decode(),'orderCount':len(rows)}

def archive(app,user,ident):
    with app.db() as conn:
        authorize(conn,user)
        row=conn.execute('SELECT * FROM offline_orders WHERE id=?',(ident,)).fetchone()
        if row is None:raise ValueError('订单不存在')
        return app.offline.public(row)
