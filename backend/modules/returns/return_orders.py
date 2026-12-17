"""Supplier returns: compact intake, versioned fee negotiation and audited completion."""
from shared import list_sort
import json
import re
import secrets
from datetime import datetime
from urllib.parse import parse_qs

from core import concurrency
from core import numeric_values
from shared import attachments
from shared import order_videos

STATUSES = {'waiting': '待供应商收货', 'negotiating': '协商沟通', 'completed': '已完结'}


def initialize(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS return_orders(
        id TEXT PRIMARY KEY, tracking_no TEXT NOT NULL UNIQUE, supplier_id TEXT NOT NULL,
        supplier_name TEXT NOT NULL, reason TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
        products TEXT NOT NULL, images TEXT NOT NULL DEFAULT '[]', videos TEXT NOT NULL DEFAULT '[]',
        shop_name TEXT NOT NULL, erp_order_no TEXT NOT NULL DEFAULT '',
        original_amount INTEGER NOT NULL, deduction_amount INTEGER, final_amount INTEGER,
        supplier_result TEXT NOT NULL DEFAULT '', proposal_revision INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'waiting', creator_id INTEGER NOT NULL, creator_name TEXT NOT NULL,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL, completed_at TEXT NOT NULL DEFAULT '',
        timeline TEXT NOT NULL DEFAULT '[]', row_revision INTEGER NOT NULL DEFAULT 1)''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_returns_unit_date ON return_orders(supplier_id,created_at DESC,id DESC)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_returns_status_date ON return_orders(status,created_at DESC,id DESC)')
    columns={r[1] for r in conn.execute('PRAGMA table_info(return_orders)')}
    for name, default in {'customer_charge_amount':'','deleted_at':'','deleted_by':'','original_order_info':'', 'received_date':'', 'proposal_status':'', 'rejection_reason':'', 'deduction_mode':'', 'deduction_reason':'', 'deduction_basis':'', 'deduction_images':'[]', 'deduction_videos':'[]'}.items():
        if name not in columns:
            conn.execute(f"ALTER TABLE return_orders ADD COLUMN {name} TEXT NOT NULL DEFAULT '{default}'")
    for name, definition in {'urgent':'INTEGER NOT NULL DEFAULT 0','urgent_at':"TEXT NOT NULL DEFAULT ''",'urgent_by':"TEXT NOT NULL DEFAULT ''"}.items():
        if name not in columns: conn.execute(f'ALTER TABLE return_orders ADD COLUMN {name} {definition}')
    if 'proposal_status' not in columns:
        conn.execute("UPDATE return_orders SET proposal_status=CASE WHEN status='completed' THEN 'accepted' WHEN status='negotiating' AND deduction_amount IS NOT NULL AND supplier_result!='' THEN 'pending' ELSE '' END")


def authorize(user, row=None):
    if user['role'] == 'service': return
    if user['role'] not in ('repair','supplier') or not user['supplier_id']:
        raise PermissionError('仅客服和对应维修单位账号可访问退货订单')
    if row is not None and row['supplier_id'] != user['supplier_id']:
        raise PermissionError('无权访问其他供应商的退货订单')


def product_model(item):
    # Older rows had separate product name/specification; retain both in the combined field.
    return ' '.join(str(item.get(k,'')).strip() for k in ('name','model') if str(item.get(k,'')).strip())


def public(row, user, detail=True):
    authorize(user, row)
    return project(row, detail, user['role'] in ('service','admin'))


def project(row, detail=True, include_customer=False):
    result = dict(row)
    result['products']=[{'model':product_model(item),'quantity':item['quantity']} for item in json.loads(row['products'])]
    removed=('images','videos','shop_name','erp_order_no','original_amount','final_amount','deduction_basis')
    if not include_customer: removed+=('customer_charge_amount','notes')
    result['timeline']=[{k:v for k,v in event.items() if k not in removed} for event in json.loads(row['timeline'])] if detail else []
    for key in ('deduction_images','deduction_videos'): result[key]=json.loads(row[key]) if detail else []
    for key in removed: result.pop(key,None)
    result['version'] = concurrency.version(row)
    return result


def reject_media(data):
    if any(data.get(key) for key in ('images','videos')):
        raise ValueError('退货订单已取消图片和视频，请刷新页面后提交')


def text(data, key, maximum=5000, required=False):
    value = data.get(key, '')
    if not isinstance(value, str): raise ValueError('文字字段格式不正确')
    value = value.strip()
    if required and not value: raise ValueError('请完整填写带星号的字段')
    if len(value) > maximum: raise ValueError(f'文字内容最多{maximum}字')
    return value


class ReturnOrders:
    def __init__(self, db, now, master):
        self.db, self.now, self.master = db, now, master

    def row(self, conn, user, ident):
        authorize(user)
        row = conn.execute('SELECT * FROM return_orders WHERE id=?', (ident,)).fetchone()
        if not row: raise ValueError('退货订单不存在')
        authorize(user, row)
        return row

    def get(self, user, ident):
        with self.db() as conn: return public(self.row(conn, user, ident), user)

    def config(self, user):
        authorize(user)
        if user['role'] != 'service': return {'units': []}
        config = self.master.snapshot(user)
        allowed = config['user']['allowedRepairUnits']
        return {'units': [x for x in config['units'] if x['enabled'] and x['kind']=='supplier' and (not allowed or x['id'] in allowed)]}

    def list(self, user, query, admin=False, export_ids=False):
        if admin:
            if user['role']!='admin': raise PermissionError('仅管理员可以查看全部退货订单')
            # Read-only administrative projection; business actions retain their role checks.
            user={**dict(user),'role':'service'}
        authorize(user)
        q = parse_qs(query)
        page = max(1, int(q.get('page', ['1'])[0])); size = min(100, max(1, int(q.get('pageSize', ['100'])[0])))
        clauses, args = ["deleted_at=''"], []
        if user['role'] != 'service': clauses.append('supplier_id=?'); args.append(user['supplier_id'])
        status = q.get('status', [''])[0]
        if status and status not in STATUSES: raise ValueError('订单状态不正确')
        direction=q.get('dateDirection',[''])[0]
        if direction not in ('','asc','desc'): raise ValueError('时间排序不正确')
        sort_since=q.get('sortSince',[''])[0]
        if sort_since and not re.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}',sort_since): raise ValueError('排序时间不正确')
        search = q.get('q', [''])[0].strip()[:200]
        if search:
            fields = ['tracking_no', 'products', 'reason', 'supplier_name', 'creator_name']
            if user['role']=='service': fields.append('notes')
            clauses.append('(' + ' OR '.join('instr(lower('+f+'),lower(?))>0' for f in fields) + ')')
            args += [search]*len(fields)
        supplier = q.get('supplier', [''])[0]
        if supplier:
            clauses.append('supplier_id=?'); args.append(supplier)
        start, end = q.get('start', [''])[0], q.get('end', [''])[0]
        for value in (start, end):
            if value:
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value): raise ValueError('日期格式不正确')
                datetime.strptime(value, '%Y-%m-%d')
        if start and end and start > end: raise ValueError('开始日期不能晚于结束日期')
        if start:
            clauses.append('created_at>=?'); args.append(start+' 00:00:00')
        if end:
            clauses.append('created_at<=?'); args.append(end+' 23:59:59')
        where = ' WHERE '+' AND '.join(clauses) if clauses else ''
        with self.db() as conn:
            # Counts and the current page share one snapshot and the same visibility/search scope.
            conn.execute('BEGIN')
            counts = dict.fromkeys(STATUSES, 0)
            counts_where=where+(' AND ' if where else ' WHERE ')+"deleted_at=''"
            counts.update(dict(conn.execute('SELECT status,count(*) FROM return_orders'+counts_where+' GROUP BY status', args).fetchall()))
            total = counts[status] if status else sum(counts.values())
            if status:
                where += (' AND ' if where else ' WHERE ') + 'status=?'
                args.append(status)
            active_total=total
            total=conn.execute('SELECT count(*) FROM return_orders'+where,args).fetchone()[0]
            sort_args=[]
            fields={'created_at':'created_at','received_date':'received_date','tracking_no':'tracking_no','original_order_info':'original_order_info','supplier_name':'supplier_name','products':"COALESCE((SELECT group_concat(json_extract(value,'$.model'),' ') FROM json_each(products)),'')",'creator_name':'creator_name','reason':'reason','status':'status'}
            raw=q.get('sortRules',[''])[0]
            if not raw and direction: raw=json.dumps([{'key':'created_at','direction':direction}])
            ordering='urgent DESC,CASE WHEN urgent=1 THEN urgent_at END DESC,'+list_sort.ordering(conn,raw,fields,('created_at','received_date'))
            snapshot=self.now()
            if export_ids:
                return [r['id'] for r in conn.execute('SELECT id FROM return_orders'+where+' ORDER BY '+ordering,args+sort_args)]
            rows = conn.execute('SELECT * FROM return_orders'+where+' ORDER BY '+ordering+' LIMIT ? OFFSET ?', args+sort_args+[size, (page-1)*size]).fetchall()
        return {'items': [public(x, user, False) for x in rows], 'total': total, 'activeTotal':active_total, 'page': page, 'pageSize': size, 'counts': counts, 'sortSnapshot':snapshot}

    def fields(self, conn, user, data, old=None):
        tracking = text(data, 'tracking_no', 100, True)
        supplier = text(data, 'supplier_id', 100, True)
        if (not old or supplier!=old['supplier_id']) and self.master.unit_kind(supplier,conn)!='supplier': raise ValueError('请选择实际供应商')
        fresh = conn.execute('SELECT * FROM users WHERE id=?', (user['id'],)).fetchone()
        allowed = json.loads(fresh['allowed_units'])
        if (not old or supplier != old['supplier_id']) and allowed and supplier not in allowed:
            raise PermissionError('该客服账号未分配此供应商')
        name = self.master.validate_unit(conn, supplier, old['supplier_id'] if old else None)
        reject_media(data)
        items = data.get('products')
        if not isinstance(items, list) or not 1 <= len(items) <= 100: raise ValueError('请填写1至100项产品明细')
        products=[]
        for item in items:
            if not isinstance(item, dict): raise ValueError('产品明细格式不正确')
            quantity=str(item.get('quantity','')).strip()
            if not re.fullmatch(r'[1-9][0-9]{0,5}',quantity): raise ValueError('数量须为1至999999的整数')
            model=text(item,'model',500,True)
            if item.get('name'): model=text(item,'name',200)+' '+model
            products.append({'model':model,'quantity':int(quantity)})
        return dict(original_order_info=text(data,'original_order_info') if 'original_order_info' in data else (old['original_order_info'] if old else ''), tracking_no=tracking, received_date=text(data,'received_date'), supplier_id=supplier, supplier_name=name,
                    reason=text(data,'reason'), notes=text(data,'notes'),
                    products=json.dumps(products,ensure_ascii=False))

    def event(self, user, action, **extra):
        return dict(time=self.now(), actor=user['name'], account=user['account'], role=user['role'], text=action, **extra)

    def save(self, user, data, ident=None, expected='', key=''):
        if user['role'] != 'service': raise PermissionError('只有客服可以新建和编辑退货订单')
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE'); concurrency.actor(conn, user)
            if not ident:
                previous = concurrency.replay(conn, user, key, 'return:create', data)
                if previous: return public(self.row(conn, user, previous), user)
            old = self.row(conn, user, ident) if ident else None
            if old:
                if old['deleted_at']: raise ValueError('订单已删除，仅供查看')
                concurrency.check(old, expected)
                if old['status'] == 'completed': raise ValueError('已完结的退货订单不能修改')
            fields = self.fields(conn, user, data, old)
            if old and old['status'] != 'waiting' and fields['supplier_id'] != old['supplier_id']:
                raise ValueError('供应商收货后不能变更供应商')
            if conn.execute('SELECT 1 FROM return_orders WHERE TRACKING_KEY(tracking_no)=TRACKING_KEY(?) AND id!=?', (fields['tracking_no'], ident or '')).fetchone():
                raise ValueError('退货快递单号已存在，请查看已有退货单')
            ident = ident or 'RT'+secrets.token_hex(12)
            tm = self.now()
            if old:
                changed = [k for k,v in fields.items() if old[k] != v]
                if not changed: return public(old, user)
                labels={'original_order_info':'原订单信息','tracking_no':'退货快递单号','received_date':'签收日期','supplier_id':'供应商','reason':'退货原因','notes':'内部备注','products':'产品明细'}
                names=list(dict.fromkeys(labels[k] for k in changed if k in labels))
                event=self.event(user,'修改了'+'、'.join(names))
                if old['status']=='negotiating' and any(key!='notes' for key in changed):
                    fields.update(deduction_amount=None, final_amount=None, supplier_result='', proposal_revision=old['proposal_revision']+1,
                                  deduction_images='[]',deduction_videos='[]',deduction_mode='',deduction_reason='',proposal_status='',rejection_reason='')
                    event['text']+='；需供应商重新确认'
                timeline=json.loads(old['timeline'])+[event]
                fields.update(timeline=json.dumps(timeline,ensure_ascii=False),updated_at=tm,row_revision=old['row_revision']+1)
                conn.execute('UPDATE return_orders SET '+','.join(k+'=?' for k in fields)+' WHERE id=?', list(fields.values())+[ident])
            else:
                fields.update(shop_name='',original_amount=0,id=ident,creator_id=user['id'],creator_name=user['name'],created_at=tm,updated_at=tm,
                              timeline=json.dumps([self.event(user,'新建退货订单，等待供应商收货')],ensure_ascii=False))
                conn.execute('INSERT INTO return_orders('+','.join(fields)+') VALUES('+','.join('?' for _ in fields)+')',list(fields.values()))
                concurrency.remember(conn,user,key,'return:create',data,ident)
            return public(self.row(conn,user,ident),user)

    def action(self, user, ident, data, expected, key=''):
        authorize(user)
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE');concurrency.actor(conn,user)
            replay = concurrency.replay(conn,user,key,'return:action:'+ident,data)
            row=self.row(conn,user,ident)
            if row['deleted_at']: raise ValueError('订单已删除，仅供查看')
            if replay: return public(row,user)
            concurrency.check(row,expected)
            if row['status']=='completed': raise ValueError('订单已经完结')
            reject_media(data)
            action=data.get('action');fields={};extra={}
            if action=='tracking':
                if user['role']!='service': raise PermissionError('仅客服可以修改退货快递单号')
                value=text(data,'tracking_no',100,True)
                if conn.execute('SELECT 1 FROM return_orders WHERE TRACKING_KEY(tracking_no)=TRACKING_KEY(?) AND id!=?',(value,ident)).fetchone(): raise ValueError('退货快递单号已存在')
                fields['tracking_no']=value
                label='修改退货快递单号：'+row['tracking_no']+' → '+value
            elif action=='urgent':
                if user['role']!='service': raise PermissionError('仅客服可以设置加急置顶')
                if type(data.get('urgent')) is not bool: raise ValueError('加急状态不正确')
                fields.update(urgent=int(data['urgent']),urgent_at=self.now() if data['urgent'] else '',urgent_by=user['name'])
                label='客服加急置顶' if data['urgent'] else '客服取消加急'
            elif action=='refund':
                if user['role']=='service': raise PermissionError('请由对应供应商确认收货并退款')
                if data.get('confirm') is not True: raise ValueError('请确认已收货并退款')
                fields.update(status='completed',completed_at=self.now(),deduction_mode='none',deduction_amount=0,
                              deduction_images='[]',deduction_videos='[]',final_amount=None,supplier_result='已收货并退款',proposal_status='accepted',rejection_reason='',deduction_reason='',
                              proposal_revision=row['proposal_revision']+1)
                label='供应商确认已收货并退款，退货订单完结'
            elif action=='propose':
                if user['role']=='service': raise PermissionError('请由对应供应商提交扣费协商')
                if data.get('deduction_mode','deduct')!='deduct': raise ValueError('流程已调整，不扣费请使用直接收货并退款')
                value=numeric_values.amount(data.get('deduction_amount'),positive=True)
                reason=text(data,'deduction_reason',required=True)
                photos=attachments.clean(data.get('deduction_images',[]),'扣费图片')
                videos=order_videos.attach_return(conn,ident,data.get('deduction_videos',[]),user,'return_deduction')
                fields.update(deduction_images=json.dumps(photos,ensure_ascii=False),deduction_videos=videos,status='negotiating',deduction_mode='deduct',deduction_amount=int(value),deduction_reason=reason,
                              final_amount=None,supplier_result='扣费协商',proposal_status='pending',rejection_reason='',
                              proposal_revision=row['proposal_revision']+1)
                extra={k:fields[k] for k in ('deduction_amount','deduction_reason','proposal_revision')}
                extra.update(deduction_images=photos,deduction_videos=json.loads(videos))
                label='供应商提交扣费协商，等待客服确认'
            elif action in ('complete','reject'):
                if user['role']!='service': raise PermissionError('只有客服可以确认或拒绝扣费协商')
                if row['status']!='negotiating' or row['proposal_status']!='pending':
                    raise ValueError('请等待供应商重新提交扣费协商')
                extra={k:row[k] for k in ('deduction_amount','deduction_reason','proposal_revision')}
                if action=='reject':
                    reason=text(data,'rejection_reason',required=True)
                    fields.update(proposal_status='rejected',rejection_reason=reason)
                    extra['rejection_reason']=reason
                    label='客服拒绝扣费方案，退回供应商继续协商'
                else:
                    if data.get('confirm') is not True: raise ValueError('请确认扣费方案')
                    amount=str(data.get('customer_charge_amount','')).strip()
                    if amount and not re.fullmatch(r'(0|[1-9][0-9]{0,8})',amount): raise ValueError('向客户收取金额须为0至999999999的整数')
                    fields.update(status='completed',proposal_status='accepted',completed_at=self.now(),customer_charge_amount=amount)
                    extra['customer_charge_amount']=amount
                    label='客服确认扣费方案，退货订单完结'
            else: raise ValueError('退货流程已调整，请刷新页面后操作')
            if fields.get('status')=='completed': fields.update(urgent=0,urgent_at='',urgent_by='')
            timeline=json.loads(row['timeline'])+[self.event(user,label,**extra)]
            fields.update(timeline=json.dumps(timeline,ensure_ascii=False),updated_at=self.now(),row_revision=row['row_revision']+1)
            conn.execute('UPDATE return_orders SET '+','.join(k+'=?' for k in fields)+' WHERE id=?',list(fields.values())+[ident])
            concurrency.remember(conn,user,key,'return:action:'+ident,data,ident)
            return public(self.row(conn,user,ident),user)
