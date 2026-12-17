"""Read-only finance projections. Export is re-authorized against current order scope."""
import base64
import json
from decimal import Decimal
from modules.work import finance_tasks
from shared.export_selection import select
from shared.offline_export import workbook, MIME
from modules.returns.return_orders import product_model

REPAIR_FIELDS=[('created_at','建单时间'),('tracking_no','退回快递单号'),('out_tracking','寄回客户单号'),('cod','到付运费（元）'),('recipient','收件人信息'),('product','产品与问题'),('cost','成本（元）'),('charge','收客户（元）'),('owner_name','负责人'),('unit','维修单位'),('collection_entity','收款主体'),('invoice_label','开票情况'),('invoice_entity','我司开票方')]
RETURN_FIELDS=[('created_at','时间'),('tracking_no','退货物流'),('original','原订单信息'),('unit','供应商'),('product','型号/数量'),('deduction','扣费金额（元）'),('charge','向客户收取金额（元）')]

def handle(app,user,kind,ids=None,export=False):
    if user['role'] not in ('finance','tax'):raise PermissionError('仅财务账号可以查看')
    if kind not in ('repair_orders','return_orders'):raise ValueError('订单类型不正确')
    with app.db() as conn:
        fresh=conn.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone()
        if not fresh or fresh['role'] not in ('finance','tax'):raise PermissionError('仅财务或财税账号可以查看')
        finance_tasks.require(fresh,kind)
        if kind=='repair_orders':
            records=conn.execute("""SELECT o.id,o.created_at,o.updated_at,o.tracking_no,o.return_tracking_no,o.supplier_return_tracking,
                o.cod_amount,o.address,o.customer,o.phone,o.customer_channel,o.customer_id,o.product,o.reason,o.fault_detail,o.supplier_id,
                CASE WHEN owner.enabled=1 AND owner.approved=1 AND owner.role='service'
                     THEN owner.name ELSE o.owner_service END AS owner_name,
                COALESCE(NULLIF(u.name,''),o.supplier_name) AS unit,o.repair_mode,o.repair_unit_kind,
                o.charge_required,o.supplier_quote,o.damage_fee,o.supplier_payment_amount,
                o.collection_entity,o.invoice_status,o.invoice_entity,o.billing_record,o.customer_charge_amount,o.customer_final_fee,json_array_length(o.charge_proof_images) AS proof_count
                FROM orders o LEFT JOIN repair_units u ON u.id=o.supplier_id
                LEFT JOIN users owner ON owner.account=o.owner_service_account
                WHERE o.status=4 AND o.deleted_at='' AND o.merged_into='' ORDER BY o.updated_at DESC,o.id DESC""")
            rows=[]
            for r in records:
                # Match the customer-service list, including explicit zero amounts.
                charge=r['customer_charge_amount']
                if charge in ('',None):charge=r['customer_final_fee']
                billing=json.loads(r['billing_record'] or '{}')
                invoice=billing.get('invoiceStatus') or r['invoice_status'] or 'pending'
                invoice='none' if invoice=='none' else 'issued' if invoice in ('issued','delivered') else 'pending'
                rows.append(dict(collection_entity=billing.get('company') or r['collection_entity'] or '',invoice_status=invoice,invoice_label={'none':'无需开票','issued':'已开票','pending':'未开票'}[invoice],invoice_entity=billing.get('invoiceEntity') or r['invoice_entity'] or '',id=r['id'],created_at=r['created_at'],updated_at=r['updated_at'],tracking_no=r['tracking_no'],
                    out_tracking=r['return_tracking_no'] or r['supplier_return_tracking'],cod=r['cod_amount'],
                    recipient='\n'.join(v for v in (' · '.join(str(r[k]) for k in ('customer_channel','customer_id') if r[k]),r['address'] or ' '.join(str(r[k] or '') for k in ('customer','phone'))) if v),
                    product='\n'.join(str(r[k]) for k in ('product','reason','fault_detail') if r[k]),
                    proof_count=r['proof_count'] or 0,cost=app.repair_cost(r),charge=charge,owner_name=r['owner_name'],unit=r['unit'] or '',unit_id=r['supplier_id']))
        else:
            records=conn.execute("""SELECT r.id,r.created_at,r.updated_at,r.tracking_no,r.original_order_info,r.products,
                r.supplier_id,COALESCE(NULLIF(u.name,''),r.supplier_name) AS unit,r.status,r.deduction_amount,r.customer_charge_amount
                FROM return_orders r LEFT JOIN repair_units u ON u.id=r.supplier_id
                WHERE r.deleted_at='' ORDER BY r.updated_at DESC,r.id DESC""")
            rows=[dict(id=r['id'],created_at=r['created_at'],updated_at=r['updated_at'],tracking_no=r['tracking_no'],
                original=r['original_order_info'],product='\n'.join(product_model(p)+' × '+str(p.get('quantity',''))+'件' for p in json.loads(r['products'])),
                unit=r['unit'] or '',unit_id=r['supplier_id'],status=r['status'],deduction=r['deduction_amount'],charge=r['customer_charge_amount']) for r in records]
    if not export:return {'items':rows}
    if ids is None:raise ValueError('请选择导出范围')
    rows=select(rows,ids)
    fields=REPAIR_FIELDS if kind=='repair_orders' else RETURN_FIELDS
    title='维修订单' if kind=='repair_orders' else '退货订单'
    values=[[('' if r.get(k) in ('',None) else Decimal(str(r[k]))) if k in ('cod','cost','charge','deduction') else r.get(k,'') for k,_ in fields] for r in rows]
    content=workbook([(title,[v for _,v in fields],values)],{v:30 for _,v in fields})
    return {'filename':title+'_'+app.now()[:10]+'.xlsx','mimeType':MIME,'content':base64.b64encode(content).decode(),'orderCount':len(rows)}


def proofs(app,user,ident):
    if user['role'] not in ('finance','tax'):raise PermissionError('仅财务账号可以查看')
    with app.db() as conn:
        fresh=conn.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone()
        if fresh is None or fresh['role'] not in ('finance','tax'):raise PermissionError('仅财务账号可以查看')
        finance_tasks.require(fresh,'repair_orders')
        row=conn.execute("SELECT charge_proof_images FROM orders WHERE id=? AND status=4 AND deleted_at='' AND merged_into=''",(ident,)).fetchone()
        if row is None:raise PermissionError('订单不存在或不在可查看范围内')
        return {'items':json.loads(row['charge_proof_images'] or '[]')}


def return_row(conn,user,ident):
    if user['role']!='finance':raise PermissionError('仅财务账号可以查看')
    fresh=conn.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone()
    if fresh is None or fresh['role']!='finance':raise PermissionError('仅财务账号可以查看')
    finance_tasks.require(fresh,'return_orders')
    row=conn.execute("SELECT * FROM return_orders WHERE id=? AND deleted_at=''",(ident,)).fetchone()
    if row is None:raise PermissionError('订单不存在或不在可查看范围内')
    return row


def return_archive(app,user,ident):
    from modules.returns.return_orders import project
    with app.db() as conn:
        return project(return_row(conn,user,ident),include_customer=True)

def repair_row(conn,user,ident):
    if user['role'] not in ('finance','tax'):raise PermissionError('仅财务账号可以查看')
    fresh=conn.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone()
    if fresh is None or fresh['role'] not in ('finance','tax'):raise PermissionError('仅财务账号可以查看')
    finance_tasks.require(fresh,'repair_orders')
    row=conn.execute("SELECT * FROM orders WHERE id=? AND status=4 AND deleted_at='' AND merged_into=''",(ident,)).fetchone()
    if row is None:raise PermissionError('订单不存在或不在可查看范围内')
    return row


def repair_archive(app,user,ident):
    with app.db() as conn:
        row=repair_row(conn,user,ident)
        result=app.order_public(row,role='service')
        result.pop('linkedDrafts',None)
        return result
