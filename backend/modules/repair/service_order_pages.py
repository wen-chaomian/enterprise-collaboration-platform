from core.database import table_info
"""Page service repair orders without changing their existing detail representation."""
from shared import list_sort
from core.read_cache import table_projection
import hashlib
import json
import threading
from collections import OrderedDict
from datetime import datetime, timedelta
from functools import cmp_to_key

# These are sorting baselines, not cached order data. They keep subsequent edits
# above ordinary date-sorted rows, including edits outside the displayed page.
_baselines = OrderedDict()
_lock = threading.Lock()
GROUPS = {'draft': (-1,), 'receive': (0, 7), 'inspect': (1, 8),
          'service': (6, 9), 'repair': (2, 10), 'return': (3, 11), 'done': (4,)}
RECEIPTS = ('维修组登记收件，等待检测', '维修组扫码收件并核对资料',
            '供应商已确认收件，开始检测', '客服确认其他供应商订单收件，开始处理')


def matches(row, group):
    shipping = row['status'] == 3 or (row['status'] == 10 and row['supplier_result'] and row['address'])
    if group == 'repair':
        return row['status'] in GROUPS[group] and not shipping
    if group == 'return':
        return row['status'] in GROUPS[group] or shipping
    return row['status'] in GROUPS[group]


def listing(app, conn, user, query, export_ids=False):
    get = lambda key, default='': query.get(key, [default])[0]
    page = max(1, int(get('page', '1')))
    clauses = ["deleted_at=''", "merged_into=''"]
    args = []
    if get('unit', 'all') != 'all':
        clauses.append('supplier_id=?')
        args.append(get('unit'))
    flag = get('flag', 'all')
    if flag not in ('all','none','red','yellow','green','purple'):
        raise ValueError('标记筛选无效')
    if flag != 'all':
        clauses.append('service_flag=?')
        args.append('' if flag == 'none' else flag)
    period = get('range', '30')
    if period == 'month':
        start = datetime.strptime(get('month') + '-01', '%Y-%m-%d')
        end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    else:
        days = int(period)
        if days not in (7, 30, 90):
            raise ValueError('时间范围无效')
        end = app.beijing_now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        start = end - timedelta(days=days)
    clauses.extend(('created_at>=?', 'created_at<?'))
    args.extend((start.strftime('%Y-%m-%d'), end.strftime('%Y-%m-%d')))
    if get('q').strip():
        fields = ('tracking_no', 'order_no', 'erp_order_no', 'supplier_out_tracking',
                  'supplier_return_tracking', 'return_tracking_no', 'product', 'customer_channel',
                  'customer_id', 'owner_service', 'owner_service_account', 'address', 'customer', 'phone')
        clauses.append("instr(lower(" + " || ' ' || ".join("COALESCE(" + f + ",'')" for f in fields) + "),?)>0")
        args.append(get('q').strip().lower())
    reads = app.order_messages.reads(conn, user['account'])
    direction = get('sort')
    fields={'createdAt':'created_at','tracking':'tracking_no','address':'address','product':'product','ownerService':'owner_service','supplierName':'supplier_name','status':'status'}
    rules=list_sort.parse(get('sortRules'),fields,('createdAt',))
    if not rules and direction in ('asc','desc'): rules=[{'key':'createdAt','direction':direction}]
    # Sorting metadata and communication are read across the matching set. Full records,
    # histories and existing compact attachment references are returned for one page.
    columns = 'id,row_revision,status,urgent,urgent_at,updated_at,created_at,address,supplier_result,supplier_received_at,tracking_no,product,owner_service,supplier_name,service_messages'
    if direction in ('asc', 'desc'):
        columns += ',logs'
    columns += ',owner_service_account'
    sql='SELECT ' + columns + ' FROM orders WHERE ' + ' AND '.join(clauses)
    rows=table_projection(conn,('orders',),'service-repair-index',[sql,args],60,
        lambda:[dict(r) for r in conn.execute(sql,args)])
    if get('owner','mine')!='all':
        rows=[r for r in rows if r['owner_service_account']==user['account'] or
              (r['owner_service_account']=='' and r['owner_service']==(user['name'] or user['account']))]
    versions=table_projection(conn,('orders',),'service-repair-versions',[],60,
        lambda:{r['id']:r['row_revision'] for r in conn.execute("SELECT id,row_revision FROM orders WHERE deleted_at='' AND merged_into=''")})
    scope = (getattr(app, 'DATABASE_URL', '') or str(app.DB_PATH), user['id'], user['account'])
    with _lock:
        baseline = _baselines.get(get('sortBase'))
        if baseline:
            _baselines.move_to_end(get('sortBase'))
        if baseline and baseline['scope'] != scope:
            baseline = None
    # Re-establish an expired baseline rather than failing a long-lived page.
    if direction in ('asc', 'desc') and baseline is None:
        baseline = {'scope': scope, 'versions': versions}
    for r in rows:
        read = reads.get(r['id'], {})
        messages = app.json_load(r.pop('service_messages'), [])
        r['unread'] = app.order_messages.summary(messages, 'service', read.get('messages', 0))['unreadMessageCount']
        r['pending'] = False
        if direction in ('asc', 'desc'):
            unread = r['unread']
            r['pending'] = bool(unread or app.order_messages.update_summary('service', read)['hasUnreadUpdate']
                                or baseline['versions'].get(r['id']) != r['row_revision'])
            if r['status'] in (-1, 0, 7):
                r['supplier_received_at'] = ''
            elif not r['supplier_received_at']:
                r['supplier_received_at'] = next((e.get('time', '') for e in app.json_load(r['logs'], [])
                                                 if e.get('text') in RECEIPTS), '')
            r.pop('logs')
    counts = {group: sum(bool(matches(r, group)) for r in rows) for group in GROUPS}
    unread_counts = {group: sum(r['unread'] for r in rows if matches(r, group)) for group in GROUPS}
    group = get('group')
    selected = [r for r in rows if group not in GROUPS or matches(r, group)]

    def descending(a, b):
        return (b > a) - (b < a)

    def recent(a, b):
        return descending(a['updated_at'] or a['created_at'], b['updated_at'] or b['created_at']) or descending(a['id'], b['id'])

    def compare(a, b):
        if bool(a['urgent']) != bool(b['urgent']):
            return -1 if a['urgent'] else 1
        if a['urgent']:
            return descending(a['urgent_at'], b['urgent_at']) or recent(a, b)
        # Preserve legacy clients' update priority; the unified UI sends sortRules.
        if not get('sortRules') and direction in ('asc','desc'):
            if a['pending'] != b['pending']:return -1 if a['pending'] else 1
            if a['pending']:return recent(a,b)
        for rule in rules:
            left,right=a[fields[rule['key']]],b[fields[rule['key']]]
            if not list_sort.clean(left) or not list_sort.clean(right):
                result=list_sort.compare(left,right)
            else:
                result=list_sort.compare(left,right)*(1 if rule['direction']=='asc' else -1)
            if result:return result
        return recent(a,b)

    selected.sort(key=cmp_to_key(compare))
    if export_ids:return [r['id'] for r in selected]
    total = len(selected)
    page = min(page, max(1, (total + 99) // 100))
    ids = [r['id'] for r in selected[(page - 1) * 100:page * 100]]
    watch = list(dict.fromkeys(x for x in get('watch').split(',') if x))[:8]
    wanted = list(dict.fromkeys(ids + watch))
    records = compact_records(app, conn, user, wanted, reads)
    snapshot = hashlib.sha256(json.dumps([scope, versions], sort_keys=True).encode()).hexdigest()
    with _lock:
        _baselines[snapshot] = {'scope': scope, 'versions': versions}
        _baselines.move_to_end(snapshot)
        while len(_baselines) > 256:
            _baselines.popitem(last=False)
    return {'items': [records[i] for i in ids], 'watched': [records[i] for i in watch if i in records and i not in ids],
            'missing': [i for i in watch if i not in records], 'page': page, 'total': total, 'counts': counts, 'unreadCounts': unread_counts,
            'snapshot': snapshot, 'revision': app.order_sync_revision(conn, user)}

# Compact records contain authenticated attachment references, never inline bytes.
# Reuse the order and overlay the current viewer’s read state on each response.
_record_cache = OrderedDict()

def compact_records(app, conn, user, ids, reads):
    if not ids:
        return {}
    identity = ('postgresql', app.DATABASE_URL) if getattr(app, 'DATABASE_URL', '') else (str(app.DB_PATH.resolve()), app.DB_PATH.stat().st_ino)
    metadata = conn.execute('SELECT id,row_revision,repair_seen_revision FROM orders WHERE deleted_at=\'\' AND merged_into=\'\' AND id IN (' + ','.join('?' for _ in ids) + ')', ids).fetchall()
    keys = {r['id']: (identity, r['id'], r['row_revision'], r['repair_seen_revision']) for r in metadata}
    records = {}
    with _lock:
        for ident, key in keys.items():
            if key in _record_cache:
                records[ident] = _record_cache[key]
                _record_cache.move_to_end(key)
    missing = [i for i in keys if i not in records]
    if missing:
        for row in conn.execute('SELECT * FROM orders WHERE id IN (' + ','.join('?' for _ in missing) + ')', missing):
            value = app.lazy_attachments.compact(app.order_public(row, 'service', '', {}), 'orders', row['id'])
            records[row['id']] = value
            with _lock:
                _record_cache[keys[row['id']]] = value
                while len(_record_cache) > 512:
                    _record_cache.popitem(last=False)
    # Apply the shared service cursor and personal document notices to the original
    # message positions; compact attachment references may differ.
    for ident,base in records.items():
        state=reads.get(ident,{})
        count=sum(app.order_messages.is_communication(m) and m.get('role') in ('repair','supplier')
                  for m in base['serviceMessages'][max(0,state.get('messages',0)):])
        records[ident]={**base,'unreadMessageCount':count,**app.order_messages.update_summary('service',state)}
    return records


def billing(app, conn, user, export=False):
    """Own collected orders, without loading media bytes or audit histories."""
    blanks = {'images': '[]', 'fault_images': '[]', 'charge_proof_images': '[]',
              'billing_audit': '[]', 'repair_audit': '[]', 'videos': '[]', 'fault_videos': '[]',
              'logs': '[]', 'linked_drafts': '[]', 'service_messages': '[]',
              'service_private_notes': '[]', 'service_private_note': ''}
    fields = []
    for row in table_info(conn, 'orders'):
        name = row['name']
        if name in blanks:
            fields.append("'" + blanks[name] + "' AS " + name)
        elif name == 'billing_record' and export:
            keys=('supplierAmountManual','supplierAmount','invoiceType','invoiceEntity','invoiceDetails','company')
            if getattr(conn,'dialect','sqlite')=='postgresql':
                pairs=','.join("'"+key+"',billing_record::jsonb->'"+key+"'" for key in keys)
                fields.append('json_build_object('+pairs+')::text AS billing_record')
            else:
                pairs=','.join("'"+key+"',json_extract(billing_record,'$."+key+"')" for key in keys)
                fields.append('json_object('+pairs+') AS billing_record')
        elif name == 'billing_record':
            fields.append("json_build_object('supplierAmountManual',billing_record::jsonb->'supplierAmountManual','supplierAmount',billing_record::jsonb->'supplierAmount')::text AS billing_record" if getattr(conn,'dialect','sqlite')=='postgresql' else "json_object('supplierAmountManual',json_extract(billing_record,'$.supplierAmountManual'),'supplierAmount',json_extract(billing_record,'$.supplierAmount')) AS billing_record")
        else:
            fields.append(name)
    fields.append("json_array_length(charge_proof_images) AS proof_count")
    result = []
    for row in conn.execute('SELECT ' + ','.join(fields) + " FROM orders WHERE deleted_at='' AND merged_into='' AND owner_service_account=? AND payment_confirmed=1 AND CAST(COALESCE(NULLIF(TRIM(COALESCE(customer_charge_amount,customer_final_fee)),''),'0') AS REAL)>0 ORDER BY charged_at DESC,id DESC", (user['account'],)):
        record = dict(row)
        # SQLite JSON booleans become integer scalars after json_extract.
        info = app.json_load(record['billing_record'], {})
        info['supplierAmountManual'] = bool(info.get('supplierAmountManual'))
        record['billing_record'] = json.dumps(info)
        value = app.order_public(record, 'service', user['account'], {})
        value['chargeProofCount'] = record['proof_count']
        value['listSummary'] = True
        result.append(value)
    return result
