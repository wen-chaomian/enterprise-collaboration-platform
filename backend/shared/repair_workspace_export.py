"""Repair-side list exports, using exactly the customer-service workbook styling."""
import base64
import json
from decimal import Decimal
from shared.offline_export import MIME, workbook
from shared.repair_export import STATUS
from modules.returns import return_orders
from shared import order_export_fields
from shared.export_selection import select

REPAIR_HEADERS=['建单时间','快递单号','客户型号 / 问题','归属客服','检测说明','状态 / 待办','寄回单号','维修报价（元）']
RETURN_HEADERS=['日期','退货单号','原订单信息','型号规格 / 数量','退货申请人','退货原因','订单状态','扣费金额（元）']
WIDTHS=dict(zip(REPAIR_HEADERS,[22,26,32,16,36,28,24,18]))
REPAIR_HEADERS += order_export_fields.HEADERS
WIDTHS.update(order_export_fields.WIDTHS)
WIDTHS.update(dict(zip(RETURN_HEADERS,[22,26,28,32,16,32,28,18])))

def date(value):return str(value or '')[:16].replace('T',' ')
def number(value):return '' if value in ('',None) else Decimal(str(value))
def tracking(row,key,receipt):
    return str(row[key] or '')+'\n签收日期：'+str(row[receipt] or '—')
def repair_status(row):
    status=row['status'];done=bool(row['supplier_result']);address=bool(row['address'])
    shipping=status==3 or (status==10 and done and address)
    label='待发货' if shipping else '待客服补地址' if status==9 and done else STATUS[status]
    if status==11:label={'unrepaired_returned':'外修不修已退回','unrepaired_no_return':'外修不修无需寄回'}.get(row['supplier_resolution'],'外修已寄出')
    notice=('等待客服重新确认报价' if row['fee_reconfirm'] else
            '等待客服补充地址' if status==9 and done else
            '等待客服确认报价' if status in (6,9) else
            '等待客服确认无法维修' if status==5 else
            '等待客服安排发货' if status==3 else
            '可先维修，寄出前需补地址' if status==10 and not address else '')
    return label+('\n'+notice if notice else '')

def export(app,user,kind,ids=None):
    if user['role']!='service' and (user['role'] not in ('repair','supplier') or not user['supplier_id']):
        raise PermissionError('仅维修单位账号可以导出本单位订单')
    if user['role']=='service' and kind!='returns':raise PermissionError('请使用客服维修导出接口')
    if kind not in ('repairs','returns'):raise ValueError('导出类型不正确')
    if kind=='returns':return_orders.authorize(user)
    values=[]
    with app.db() as conn:
        conn.execute('BEGIN')
        if kind=='repairs':
            # Explicit columns exclude media, private fields and all history payloads.
            records=conn.execute('''SELECT id,created_at,cod_amount,repair_plan,repair_plan_at,tracking_no,supplier_received_at,logs,received_date,product,reason,owner_service,
                diagnosis,supplier_diagnosis,damage_note,status,supplier_result,supplier_resolution,address,fee_reconfirm,urgent,
                supplier_return_tracking,return_tracking_no,supplier_quote,damage_fee,charge_required,repair_mode,
                supplier_id,repair_unit_kind
                FROM orders WHERE supplier_id=? AND deleted_at='' AND merged_into='' AND status!=-1
                ORDER BY urgent DESC,CASE WHEN urgent=1 THEN urgent_at END DESC,updated_at DESC,id DESC''',(user['supplier_id'],))
            for row in select(records,ids):
                received=date(app.supplier_receipt_time(row))
                values.append([('加急\n' if row['urgent'] else '')+date(row['created_at']),
                    row['tracking_no'],
                    '客户型号：'+(row['product'] or '未填写')+('\n'+row['reason'] if row['reason'] else ''),
                    row['owner_service'] or '未分配',row['diagnosis'] or row['supplier_diagnosis'] or row['damage_note'] or '',
                    repair_status(row),row['supplier_return_tracking'] or row['return_tracking_no'] or '',number(app.repair_quote(row))]+order_export_fields.values(row,app.supplier_receipt_time))
        else:
            records=conn.execute('''SELECT id,created_at,tracking_no,received_date,original_order_info,products,creator_name,
                reason,status,proposal_status,deduction_amount,urgent FROM return_orders
                WHERE (?='service' OR supplier_id=?) AND deleted_at='' ORDER BY urgent DESC,
                CASE WHEN urgent=1 THEN urgent_at END DESC,updated_at DESC,created_at DESC,id DESC''',(user['role'],user['supplier_id']))
            for row in select(records,ids):
                status=return_orders.STATUSES.get(row['status'],'')
                if row['status']=='negotiating':status+='\n'+{'pending':'待客服确认','rejected':'客服已拒绝，待供应商处理'}.get(row['proposal_status'],'待供应商提交')
                values.append([('加急\n' if row['urgent'] else '')+date(row['created_at']),tracking(row,'tracking_no','received_date'),
                    row['original_order_info'] or '',
                    '\n'.join(return_orders.product_model(p)+' × '+str(p['quantity'])+'件' for p in json.loads(row['products'])),
                    row['creator_name'],row['reason'],status,number(row['deduction_amount'])])
    title='维修订单' if kind=='repairs' else '退货订单'
    headers=REPAIR_HEADERS if kind=='repairs' else RETURN_HEADERS
    content=workbook([(title,headers,values)],WIDTHS)
    return {'filename':title+'_'+app.now()[:10]+'.xlsx','mimeType':MIME,'content':base64.b64encode(content).decode(),'orderCount':len(values)}
