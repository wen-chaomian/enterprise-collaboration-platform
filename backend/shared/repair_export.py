"""Admin repair-order table export; reuse the tested XLSX styles and text encoding."""
import base64
import json
import re
from decimal import Decimal

from shared.offline_export import MIME, workbook
from shared import order_export_fields

HEADERS = ['快递单号', '建单时间', '产品', '产品问题', '负责人', '维修单位', '状态',
           '向客户收取金额（元）', '维修成本（元）', '收款方式', '店铺名称', '订单号／收款单号',
           '收款主体／收款公司', '客户／付款公司', '开票状态', '发票类型', '我司开票主体', '客户开票资料']
WIDTHS = dict(zip(HEADERS, [24, 20, 30, 36, 12, 20, 18, 18, 16, 14, 18, 24, 20, 20, 12, 10, 20, 28]))
HEADERS += order_export_fields.HEADERS + ['收款时间','检测说明']
WIDTHS.update(order_export_fields.WIDTHS)
WIDTHS.update({'收款时间':22,'检测说明':36})
STATUS = ['客服预录待收件', '待检测', '内部维修中', '内部维修待发货', '已完结',
          '无法维修', '内部费用待确认', '外修待收件', '外修检测中', '外修报价待确认',
          '外修维修中', '外修已寄回']


def billing_values(row, repair_cost):
    billing = json.loads(row['billing_record'] or '{}')
    if not isinstance(billing, dict):
        billing = {}
    amount = billing.get('customerAmount')
    if amount is None:
        amount = row['customer_final_fee']
    if amount == '' or amount is None:
        amount = row['customer_charge_amount']
    cost = repair_cost(row)
    method = billing.get('method') or row['payment_method']
    method = {'支付宝': '支付宝支付', '对公收款': '对公支付'}.get(method, method)
    invoice = billing.get('invoiceStatus') or row['invoice_status'] or 'none'
    return [Decimal(str(amount)) if amount not in ('', None) else '',
            Decimal(str(cost)) if cost not in ('', None) else '', method,
            billing.get('shopName', row['customer_channel']) if method == '线上支付' else '',
            billing.get('reference', '') if method != '对公支付' else '',
            billing.get('company') or row['collection_entity'],
            billing.get('payer', '') if method == '对公支付' else '',
            '无需开票' if invoice=='none' else '已开票' if invoice in ('issued', 'delivered') else '未开票',
            billing.get('invoiceType', ''),
            billing.get('invoiceEntity') or row['invoice_entity'],
            billing.get('invoiceDetails', row['invoice_details'] or row['customer_invoice_company'])]


def export(db, user, data, timestamp, repair_cost, receipt_time=None):
    if user['role'] not in ('admin','service'):
        raise PermissionError('无权导出维修订单')
    if user['role']=='service':
        from modules.repair import service_modules
        service_modules.require(user,('repair',))
    ids = data.get('ids')
    if not isinstance(ids, list) or any(not isinstance(x, str) or not x for x in ids):
        raise ValueError('请提供要导出的订单列表')
    ids = list(dict.fromkeys(ids))
    found = {}
    with db() as conn:
        # One read snapshot for all batches, without fetching images or locking writers.
        conn.execute('BEGIN')
        for offset in range(0, len(ids), 500):
            batch = ids[offset:offset + 500]
            rows = conn.execute('''SELECT o.id,o.tracking_no,o.created_at,o.product,o.reason,o.supplier_received_at,o.logs,o.cod_amount,o.repair_plan,o.repair_plan_at,o.charged_at,o.diagnosis,o.supplier_diagnosis,o.damage_note,
                CASE WHEN u.enabled=1 AND u.approved=1 AND u.role='service'
                     THEN u.name ELSE o.owner_service END AS owner_name,
                COALESCE(r.name,o.supplier_name) AS unit_name,o.status,o.supplier_result,o.supplier_resolution,
                CASE WHEN json_valid(o.billing_record) THEN json_remove(o.billing_record,'$.proofs','$.invoiceImages')
                     ELSE '{}' END AS billing_record,
                o.customer_final_fee,o.customer_charge_amount,o.payment_method,o.customer_channel,
                o.collection_entity,o.invoice_status,o.invoice_entity,o.invoice_details,o.customer_invoice_company,
                o.supplier_id,o.charge_required,o.supplier_quote,o.repair_mode,o.damage_fee,o.supplier_payment_amount
                FROM orders o LEFT JOIN users u ON u.account=o.owner_service_account
                LEFT JOIN repair_units r ON r.id=o.supplier_id
                WHERE o.deleted_at='' AND o.merged_into='' AND o.id IN (''' + ','.join('?' for _ in batch) + ')', batch)
            found.update((row['id'], dict(row)) for row in rows)
    if len(found) != len(ids):
        raise ValueError('部分订单已被删除，请刷新订单列表后重新导出')
    values = []
    for order_id in ids:
        row = found[order_id]
        status = row['status']
        label = ('待补单号' if status==-1 else '待客服补地址' if status == 9 and row['supplier_result'] else
                 STATUS[status] if isinstance(status, int) and 0 <= status < len(STATUS) else '未知状态')
        created = re.sub(r'^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}).*$', r'\1 \2', row['created_at'])
        if status==11:label={'unrepaired_returned':'外修不修已退回','unrepaired_no_return':'外修不修无需寄回'}.get(row['supplier_resolution'],'外修已寄出')
        values.append(['待补单号' if status==-1 else row['tracking_no'], created, row['product'], row['reason'] or '', row['owner_name'], row['unit_name'], label]
                      + billing_values(row, repair_cost)+order_export_fields.values(row,receipt_time or (lambda r:r['supplier_received_at']))+[row['charged_at'],row['diagnosis'] or row['supplier_diagnosis'] or row['damage_note']])
    stamp = timestamp[:16].replace('-', '').replace(':', '').replace(' ', '_')
    return {'filename': f'维修订单表_{stamp}.xlsx', 'mimeType': MIME,
            'content': base64.b64encode(workbook([('维修订单', HEADERS, values)], WIDTHS)).decode(),
            'orderCount': len(values)}


def export_billing(app, user, data):
    """Export the ordered UI selection within the current user's collected orders."""
    from modules.repair import service_modules, service_order_pages
    from shared.export_selection import select
    if user['role']!='service': raise PermissionError('仅客服可导出维修收款与开票')
    service_modules.require(user,('billing',))
    if not isinstance(data,dict) or not isinstance(data.get('ids'),list):
        raise ValueError('请提供当前筛选的订单列表')
    with app.db() as conn:
        conn.execute('BEGIN')
        orders=select(service_order_pages.billing(app,conn,user,export=True),data['ids'])
    headers=['收款时间','快递单号','产品','客户信息','负责人','客户收费（元）','维修成本（元）',
             '收款方式','收款公司','开票状态','发票类型','开票主体','客户开票资料']
    rows=[]
    number=lambda value: Decimal(str(value)) if value not in ('',None) else ''
    for order in orders:
        b=order.get('billingRecord') or {}
        complete=order['customerFinalFee'] not in ('',None)
        invoice=order['invoiceStatus']
        charged=order.get('customerChargeAmount') if order.get('customerChargeAmount') is not None else order['customerFinalFee']
        rows.append([order['chargedAt'] if charged not in ('',None) else '',order['trackingNo'],order['product'],
          order.get('address',''),order['ownerService'],number(order['customerFinalFee']),number(order['repairCost']),
          order['paymentMethod'],order.get('collectionEntity') or b.get('company') or order.get('chargeCompany',''),
          ('无需开票' if invoice=='none' else '已开票' if invoice in ('issued','delivered') else '未开票') if complete else '',
          b.get('invoiceType') or '',b.get('invoiceEntity') or order.get('invoiceEntity',''),
          b.get('invoiceDetails') if b.get('invoiceDetails') is not None else order.get('invoiceDetails') or order.get('customerInvoiceCompany','')])
    account=re.sub(r'[^\w-]','_',user['account'])[:60]
    stamp=app.now()[:19].replace('-','').replace(':','').replace(' ','_')
    return {'filename':f'维修收款与开票_{account}_{stamp}.xlsx','mimeType':MIME,
            'content':base64.b64encode(workbook([('维修收款与开票',headers,rows)])).decode(),
            'orderCount':len(rows)}
