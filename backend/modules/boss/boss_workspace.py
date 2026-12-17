"""Minimal read-only projections for the Boss workspace; no attachments or private repair notes."""
import json

def repair_status(r):
    status=r['status']
    if status==-1:return '待补单号'
    if status==11:return {'unrepaired_returned':'外修不修已退回','unrepaired_no_return':'外修不修无需寄回'}.get(r.get('supplier_resolution'),'外修已寄出')
    if r.get('repair_unit_kind')=='other' or r.get('supplier_id')=='OTHER':return {0:'待收件 · 客服跟进',2:'处理中 · 客服跟进',3:'待发货 · 客服跟进',4:'已完结'}.get(status,'客服跟进中')
    if status==3 or (status==10 and r.get('supplier_result') and r.get('address')):return '待发货'
    if status==9 and r.get('supplier_result'):return '待客服补地址'
    return {0:'客服预录待收件',1:'待损坏判定',2:'内部维修中',4:'已完结',5:'无法维修',6:'内部费用待确认',7:'外修待收件',8:'外修检测中',9:'外修报价待确认',10:'外修维修中'}.get(status,'处理中')

def read(app,user,kind):
    if user['role']!='boss':raise PermissionError('仅Boss账号可查看')
    if kind not in ('repairs','offline','returns'):raise ValueError('订单类型不正确')
    rows=[]
    with app.db() as conn:
        if kind=='repairs':
            for raw in conn.execute("SELECT * FROM orders WHERE deleted_at='' AND merged_into='' ORDER BY updated_at DESC,id DESC"):
                r=dict(raw)
                charge=r['customer_charge_amount'] if r['customer_charge_amount'] not in ('',None) else r['customer_final_fee']
                rows.append(dict(id=r['id'],date=r['created_at'],updated=r['updated_at'],tracking='待补单号' if r['status']==-1 else r['tracking_no'],received=app.supplier_receipt_time(raw),cod=r.get('cod_amount'),recipient='\n'.join(str(v) for v in [' · '.join(v for v in (r.get('customer_channel'),r.get('customer_id')) if v),r.get('address') or ' '.join(str(r.get(k) or '') for k in ('customer','phone'))] if v),product='\n'.join(str(r.get(k) or '') for k in ('product','purchase_date','reason') if r.get(k)),cost=app.repair_cost(raw),charge=charge,owner=r['owner_service'],owner_id=r['owner_service_account'],unit=r['supplier_name'],unit_id=r['supplier_id'],status=repair_status(r),status_id=repair_status(r)))
        elif kind=='returns':
            for raw in conn.execute("SELECT * FROM return_orders WHERE deleted_at='' ORDER BY updated_at DESC,id DESC"):
                r=dict(raw);products=json.loads(r['products']);rows.append(dict(id=r['id'],date=r['created_at'],updated=r['updated_at'],tracking=r['tracking_no'],received=r['received_date'],original=r['original_order_info'],unit=r['supplier_name'],unit_id=r['supplier_id'],product='\n'.join(str(p.get('model',''))+' × '+str(p.get('quantity',''))+'件' for p in products),reason='\n'.join(v for v in (r['reason'],r['notes']) if v),status={'waiting':'待供应商收货','negotiating':'协商沟通','completed':'已完结'}.get(r['status'],r['status']),status_id=r['status'],owner=r['creator_name'],owner_id=str(r['creator_id']),deduction=r['deduction_amount'],charge=r['customer_charge_amount']))
        else:
            companies = {row['id']: row['name'] for row in conn.execute('SELECT id, name FROM company_entities')}
            for raw in conn.execute('SELECT * FROM offline_orders ORDER BY updated_at DESC,id DESC'):
                r=app.offline.public(raw);billing=r.get('billing_record') or {};company=billing.get('company') or ''
                if not company and r.get('collection_company_id'):
                    company=companies.get(r['collection_company_id'], '')
                rows.append(dict(id=r['id'],date=r['order_date'] or r['created_at'],updated=r['updated_at'],tracking=r['local_order_no'],recipient='\n'.join(str(r.get(k) or '') for k in ('company_name','contact_name','contact_channel','contact_phone','wechat_id','platform_customer_id') if r.get(k)),product='\n'.join(' '.join(str(p.get(k) or '') for k in ('brand','model','name'))+' × '+str(p.get('quantity',''))+'件' for p in r['products']),total=r['total_amount'],received_amount=r['actual_received_amount'],customer_id=r['customer_id'],company=company,owner=r['owner_name'],owner_id=r['owner_account'],invoice={'none':'无需开票','pending':'未开票','issued':'已开票'}[r['invoice_status']],invoice_id=r['invoice_status'],invoice_type=r['invoice_type'],refunded=r['refunded'],refunded_at=r.get('refunded_at',''),refund_amount=r.get('refund_amount',''),receipt_amount=r['receipt_amount'],record_mode=r['record_mode'],status='已退款' if r['refunded'] else '正常',status_id='refunded' if r['refunded'] else 'normal'))
    return {'items':rows}
