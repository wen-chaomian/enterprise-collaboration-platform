"""Private pre-registration and atomic, version-checked reconciliation of repair orders."""
from core import tracking_numbers
import json
from core import concurrency
from modules.repair import order_messages, ownership

FIELDS = {
    'cod_amount':'到付运费',
    'customer':'客户姓名', 'phone':'电话', 'address':'客户收件信息',
    'customer_channel':'客户渠道', 'customer_id':'客户标识', 'product':'客户型号', 'supplier_model':'供应商型号',
    'reason':'退货/故障原因', 'purchase_date':'购买日期', 'received_date':'签收日期',
    'fault_detail':'故障描述', 'invoice_details':'开票资料', 'invoice_entity':'开票主体',
    'owner_service_account':'归属客服', 'customer_charge_amount':'客户收取金额',
    'supplier_payment_amount':'维修成本',
}
ARRAYS = ('fault_images','fault_videos','images','videos','service_private_notes','service_messages','billing_audit')

def load(value, fallback=None):
    return json.loads(value) if value else ([] if fallback is None else fallback)

def private(row):
    return row['status'] == -1 or bool(dict(row).get('merged_into'))

def authorize(row, user, write=False):
    if write and dict(row).get('deleted_at'): raise ValueError('订单已删除，仅供查看')
    if private(row) and user['role'] not in ('service','admin'):
        raise PermissionError('无权访问客服预登记记录')
    if write and dict(row).get('merged_into'):
        raise ValueError('预登记记录已关联，原记录仅供追溯')

def combine(left, right):
    result=list(left)
    for item in right:
        if item not in result: result.append(item)
    return result

def reconcile(app, handler, user, ident, data):
    if user['role'] not in ('service','admin'): raise PermissionError('仅客服/管理员可补填单号')
    tracking=str(data.get('trackingNo','')).strip()
    if not tracking or tracking.startswith('_draft:') or len(tracking)>100: raise ValueError('请填写有效快递单号')
    with app.db() as conn:
        conn.execute('BEGIN IMMEDIATE' if data.get('confirm') is True else 'BEGIN')
        concurrency.actor(conn,user)
        source=conn.execute('SELECT * FROM orders WHERE id=?',(ident,)).fetchone()
        if not source or source['status']!=-1 or source['merged_into']:
            raise app.OrderConflict('预登记记录已处理，请重新读取')
        authorize(source, user, write=True)
        handler.check_order_version(source)
        target=tracking_numbers.find_order(conn,tracking," AND merged_into=''")
        conflicts=[]; blockers=[]
        if target:
            if target['deleted_at']: raise ValueError('该单号对应订单已删除，不能关联')
            if target['status']==-1: raise ValueError('不能关联另一张预登记记录')
            for key,label in FIELDS.items():
                if key == 'owner_service_account' and user['role'] == 'service':
                    continue
                a,b=source[key],target[key]
                if a not in ('',None) and b not in ('',None) and str(a).strip()!=str(b).strip():
                    conflicts.append({'key':key,'label':label,'draft':a,'existing':b})
            if source['supplier_id']!=target['supplier_id']:
                blockers.append('维修单位不同：关联后沿用已有维修单的维修单位')
            if target['status']==4: blockers.append('已有维修单已完结：关联后保持已完结状态')
            if source['payment_confirmed'] and target['payment_confirmed']: blockers.append('双方均有收费记录')
        admin_needed=bool(blockers)
        if data.get('confirm') is not True:
            # Private snapshots are only returned to customer service and admins.
            return {'draft':app.order_public(source,'service',user['account']),
                    'existing':app.order_public(target,'service',user['account']) if target else None,
                    'conflicts':conflicts,'warnings':blockers,'requiresAdmin':admin_needed}
        if data.get('targetId','')!=(target['id'] if target else ''):
            raise app.OrderConflict('该单号对应的订单已变化，请重新核对')
        if target: concurrency.check(target,data.get('targetVersion',''))
        if admin_needed and user['role']!='admin': raise PermissionError('维修单位不同/订单已完结/双方均有收费记录，请管理员核对关联')
        choices=data.get('resolutions',{})
        if not isinstance(choices,dict): raise ValueError('请逐项核对冲突资料')
        for conflict in conflicts:
            if choices.get(conflict['key']) not in ('draft','existing'): raise ValueError('请确认'+conflict['label']+'使用哪份资料')
        tm=app.now();entry={'time':tm,'operator':user['name'], **ownership.audit(user, 'handled' if user['role']=='service' else 'assigned')}
        if not target:
            # Preserve the draft id and every attachment; publishing is a single transaction.
            logs=load(source['logs']);logs.append({**entry,'status':0,'text':'客服补填快递单号，转为正式维修单'})
            owner = ownership.owner_fields(user) if user['role']=='service' else {key:source[key] for key in ownership.OWNER_KEYS}
            conn.execute('UPDATE orders SET owner_service=?,owner_service_account=?,owner_service_user_id=?,tracking_no=?,status=0,logs=?,updated_at=? WHERE id=?',
                         (*owner.values(),tracking,json.dumps(logs,ensure_ascii=False),tm,ident))
            result_id=ident
        else:
            updates={}
            for key in FIELDS:
                a,b=source[key],target[key]
                if a not in ('',None) and (b in ('',None) or choices.get(key)=='draft'): updates[key]=a
            if 'owner_service_account' in updates:
                updates['owner_service']=source['owner_service'];updates['owner_service_user_id']=source['owner_service_user_id']
            if user['role']=='service': updates.update(ownership.owner_fields(user))
            if 'customer_channel' in updates: updates['customer_source_id']=source['customer_source_id']
            for key in ARRAYS:
                updates[key]=json.dumps(combine(load(target[key]),load(source[key])),ensure_ascii=False)
            for key in ('note','service_private_note'):
                updates[key]='\n'.join(dict.fromkeys(x for x in (target[key],source[key]) if x))
            logs=combine(load(target['logs']),load(source['logs']))
            logs.sort(key=lambda x:x.get('time',''))
            logs.append({**entry,'status':target['status'],'text':'客服预登记资料已关联；原编号：'+ident})
            links=load(target['linked_drafts']);links.append({'id':ident,'time':tm,'operator':user['name'],'account':user['account'],'resolutions':choices})
            updates.update(logs=json.dumps(logs,ensure_ascii=False),linked_drafts=json.dumps(links,ensure_ascii=False),updated_at=tm)
            conn.execute('UPDATE orders SET '+','.join(k+'=?' for k in updates)+' WHERE id=?',(*updates.values(),target['id']))
            order_messages.record_update(conn,target,conn.execute('SELECT * FROM orders WHERE id=?',(target['id'],)).fetchone(),user)
            # Video files are immutable. Keep original draft references for auditing, move ownership to the live order.
            conn.execute('UPDATE order_videos SET order_id=? WHERE order_id=?',(target['id'],ident))
            conn.execute('UPDATE orders SET merged_into=?,updated_at=? WHERE id=?',(target['id'],tm,ident))
            app.master.audit(conn,'orders',target['id'],user,{}, {'action':'关联客服预登记','draftId':ident,'resolutions':choices,'warnings':blockers})
            result_id=target['id']
        result=conn.execute('SELECT * FROM orders WHERE id=?',(result_id,)).fetchone()
        return {'order':app.order_public(result,user['role'],user['account']),'merged':bool(target)}
