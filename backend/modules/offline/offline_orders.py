from shared import list_sort
"""Independent customer-service offline order ledger; never advances repair workflows."""
import hashlib
import json
import re
import sqlite3
from shared import attachments
from core import concurrency
from core import numeric_values
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import date


def dumps(value):
    return json.dumps(value, ensure_ascii=False)


def company_key(value):
    return re.sub(r'\s+', '', value).casefold()


def invoice_state(value):
    # Accept old clients/history, but persist and expose the three current states.
    if value not in ('none', 'pending', 'applied', 'issued', 'delivered'):
        raise ValueError('开票状态不正确')
    return 'none' if value == 'none' else ('issued' if value in ('issued', 'delivered') else 'pending')


class OfflineOrders:
    def __init__(self, db, now, make_id, master, conflict):
        self.db, self.now, self.make_id, self.master, self.conflict = db, now, make_id, master, conflict

    def initialize(self, conn):
        if not conn.in_transaction:
            conn.execute('BEGIN IMMEDIATE')
        additions = {
            'offline_customers': {'owner_user_id': 'INTEGER', 'company_key': "TEXT DEFAULT ''", 'contact_name': "TEXT DEFAULT ''", 'customer_no': "TEXT DEFAULT ''"},
            'offline_orders': {'owner_user_id': 'INTEGER', 'company_name': "TEXT DEFAULT ''", 'contact_name': "TEXT DEFAULT ''", 'contact_channel': "TEXT DEFAULT ''", 'source_channel': "TEXT DEFAULT ''", 'record_mode': "TEXT DEFAULT 'products'", 'paid_amount': "TEXT DEFAULT ''", 'billing_record': "TEXT DEFAULT '{}'"},
        }
        for table, fields in additions.items():
            fields.update(platform_customer_id="TEXT DEFAULT ''", contact_phone="TEXT DEFAULT ''", wechat_id="TEXT DEFAULT ''", shop_name="TEXT DEFAULT ''")
            if table == 'offline_orders':
                fields.update(note_entries="TEXT DEFAULT '[]'",refunded_at="TEXT DEFAULT ''", refunded_by="TEXT DEFAULT ''", refund_amount="TEXT DEFAULT ''", reference_type="TEXT DEFAULT ''", invoice_images="TEXT DEFAULT '[]'", contract_images="TEXT DEFAULT '[]'", contract_start_date="TEXT DEFAULT ''", contract_end_date="TEXT DEFAULT ''")
            columns = {r['name'] for r in conn.execute(f'PRAGMA table_info({table})')}
            for name, definition in fields.items():
                if name not in columns:
                    conn.execute(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')
            # Stable identity survives subsequent account/name edits. Never reassign orphaned records.
            if 'owner_user_id' not in columns:
                conn.execute(f'UPDATE {table} SET owner_user_id=(SELECT id FROM users WHERE ACCOUNT_KEY(account)=ACCOUNT_KEY({table}.owner_account))')
        marker = 'offline_ledger_v2'
        if not conn.execute('SELECT 1 FROM system_settings WHERE key=?', (marker,)).fetchone():
            for row in conn.execute('SELECT id,company_name FROM offline_customers').fetchall():
                conn.execute('UPDATE offline_customers SET company_key=? WHERE id=?', (company_key(row['company_name']), row['id']))
            conn.execute("""UPDATE offline_orders SET
                company_name=COALESCE((SELECT company_name FROM offline_customers WHERE id=customer_id),''),
                contact_channel=COALESCE((SELECT contact_channel FROM offline_customers WHERE id=customer_id),''),
                source_channel=COALESCE((SELECT source_channel FROM offline_customers WHERE id=customer_id),'')""")
            # Existing mixed ERP/detail records retain both values; no money is inferred as paid.
            conn.execute('INSERT INTO system_settings(key,value) VALUES(?,?)', (marker, '1'))
        # Older schemas made the display number globally unique. Keep all record IDs,
        # fields and indexes while allowing each service owner to number independently.
        schema = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='offline_orders'").fetchone()[0]
        updated_schema = schema.replace('local_order_no TEXT UNIQUE NOT NULL', 'local_order_no TEXT NOT NULL')
        if updated_schema != schema:
            definitions = [r[0] for r in conn.execute("SELECT sql FROM sqlite_master WHERE tbl_name='offline_orders' AND type IN ('index','trigger') AND sql IS NOT NULL")]
            conn.execute('CREATE TABLE offline_orders_numbering_migration' + updated_schema[updated_schema.index('('):])
            conn.execute('INSERT INTO offline_orders_numbering_migration SELECT * FROM offline_orders')
            conn.execute('DROP TABLE offline_orders')
            conn.execute('ALTER TABLE offline_orders_numbering_migration RENAME TO offline_orders')
            for definition in definitions:
                conn.execute(definition)
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_offline_order_no_owner ON offline_orders(owner_user_id,local_order_no)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_offline_customer_identity ON offline_customers(owner_user_id,company_key)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_offline_order_identity ON offline_orders(owner_user_id,created_at)')
        conn.execute('DROP INDEX IF EXISTS idx_offline_orders_erp_unique')
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_offline_orders_owner_erp ON offline_orders(owner_user_id,erp_order_no) WHERE erp_order_no!=''")
        conn.execute('CREATE TABLE IF NOT EXISTS offline_number_sequences(prefix TEXT PRIMARY KEY, value INTEGER NOT NULL)')
        conn.execute('DROP INDEX IF EXISTS idx_offline_customer_no')
        for row in conn.execute("SELECT id,owner_user_id FROM offline_customers WHERE COALESCE(customer_no,'')='' ORDER BY created_at,id").fetchall():
            number = self.next_number(conn, row['owner_user_id'], 'k', 4, 'offline_customers', 'customer_no')
            conn.execute('UPDATE offline_customers SET customer_no=? WHERE id=?', (number, row['id']))
        conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_offline_customer_no_owner ON offline_customers(owner_user_id,customer_no)')
        marker = 'offline_invoice_three_states_v1'
        if not conn.execute('SELECT 1 FROM system_settings WHERE key=?', (marker,)).fetchone():
            conn.execute("UPDATE offline_orders SET invoice_status=CASE WHEN invoice_status IN ('issued','delivered') THEN 'issued' WHEN invoice_status='none' THEN 'none' ELSE 'pending' END, invoice_required=CASE WHEN invoice_status='none' THEN 0 ELSE 1 END")
            conn.execute('INSERT INTO system_settings(key,value) VALUES(?,?)', (marker, '1'))


    @staticmethod
    def next_number(conn, owner_id, prefix, width, table, column):
        # Caller holds the write transaction: numbering and record creation commit together.
        sequence_key = str(owner_id) + ':' + prefix
        row = conn.execute('SELECT value FROM offline_number_sequences WHERE prefix=?', (sequence_key,)).fetchone()
        if row is None:
            previous = [int(value[0][len(prefix):]) for value in conn.execute(
                f'SELECT {column} FROM {table} WHERE (owner_user_id=? OR (owner_user_id IS NULL AND ? IS NULL)) AND {column} LIKE ?', (owner_id, owner_id, prefix+'%'))
                if re.fullmatch(re.escape(prefix)+r'[0-9]+', value[0])]
            value = max(previous, default=0) + 1
            conn.execute('INSERT INTO offline_number_sequences(prefix,value) VALUES(?,?)', (sequence_key, value))
        else:
            value = row['value'] + 1
            conn.execute('UPDATE offline_number_sequences SET value=? WHERE prefix=?', (value, sequence_key))
        return prefix + str(value).zfill(width)

    @staticmethod
    def authorize(user):
        if user['role'] not in ('service', 'admin'):
            raise PermissionError('仅客服可以访问线下客户与订单')

    def owned(self, conn, table, ident, user):
        self.authorize(user)
        row = conn.execute(f'SELECT * FROM {table} WHERE id=? AND owner_user_id=?', (ident, user['id'])).fetchone()
        if not row:
            raise PermissionError('记录不存在/无权访问')
        return dict(row)

    @staticmethod
    def version(row):
        return concurrency.version(row)

    def public(self, row):
        item = dict(row)
        item['version'] = self.version(row)
        if 'products' in item:
            for key, default in [('products', []), ('note_entries', []), ('timeline', []), ('billing_record', {}), ('contract_images', []), ('invoice_images', [])]:
                item[key] = json.loads(item.get(key) or dumps(default))
            if not item['note_entries'] and item.get('notes'):
                last=next((e for e in reversed(item['timeline']) if e.get('changes',{}).get('notes',{}).get('after')==item['notes']),{})
                item['note_entries']=[{'id':'legacy','text':item['notes'],'time':last.get('date',''),'operator':last.get('account',item.get('owner_account','')),'author_id':item.get('owner_user_id')}]
            item['invoice_status'] = invoice_state(item['invoice_status'])
            item['invoice_required'] = item['invoice_status'] != 'none'
            item['refunded'] = bool(item.get('refunded_at'))
            item['receipt_amount'] = 0 if item.get('record_mode') == 'erp' else float(item.get('refund_amount') or item['total_amount']) if item['refunded'] else item['total_amount']
            item['actual_received_amount'] = 0 if item['refunded'] or item.get('record_mode') == 'erp' else item['total_amount']
        else:
            item['enabled'] = bool(item['enabled'])
        return item

    def list(self, user, customers=False):
        self.authorize(user)
        table = 'offline_customers' if customers else 'offline_orders'
        with self.db() as conn:
            rows = conn.execute(f'SELECT * FROM {table} WHERE owner_user_id=? ORDER BY created_at DESC,id DESC', (user['id'],)).fetchall()
        return [self.public(row) for row in rows]

    def get(self, user, ident, customers=False):
        with self.db() as conn:
            return self.public(self.owned(conn, 'offline_customers' if customers else 'offline_orders', ident, user))

    def admin_list(self, user, owner='', query=None):
        if user['role'] != 'admin':
            raise PermissionError('仅管理员可以管理线下订单')
        if owner not in ('', 'unassigned') and not re.fullmatch(r'[1-9][0-9]*', owner):
            raise ValueError('请选择有效客服')
        with self.db() as conn:
            conn.execute('BEGIN')
            owners = [dict(row) for row in conn.execute("""SELECT id,name,account,enabled,role FROM users
                WHERE role='service' OR id IN (SELECT owner_user_id FROM offline_orders)
                ORDER BY name,id""")]
            # Keep historical records accessible even when their user no longer exists.
            missing = conn.execute('SELECT DISTINCT owner_user_id,owner_name,owner_account FROM offline_orders WHERE owner_user_id IS NULL OR owner_user_id NOT IN (SELECT id FROM users)').fetchall()
            known = {str(row['id']) for row in owners}
            for row in missing:
                ident = str(row['owner_user_id']) if row['owner_user_id'] is not None else 'unassigned'
                if ident not in known:
                    owners.append({'id': ident, 'name': row['owner_name'] or '历史客服', 'account': row['owner_account'], 'enabled': False, 'role': 'service'})
                    known.add(ident)
            where, args = ('WHERE owner_user_id IS NULL', []) if owner == 'unassigned' else ('WHERE owner_user_id=?', [int(owner)]) if owner else ('', [])
            paged=query is not None and 'page' in query
            if paged:
                keyword=query.get('q',[''])[0].strip()[:200]
                if keyword:
                    fields=('local_order_no','company_name','contact_name','contact_phone','wechat_id','shop_name','erp_order_no','owner_name','owner_account','products','notes')
                    expression=" || ' ' || ".join("COALESCE("+f+",'')" for f in fields)
                    expression+=" || ' ' || COALESCE((SELECT customer_no FROM offline_customers WHERE id=offline_orders.customer_id),'') || ' ' || COALESCE((SELECT name || ' ' || account FROM users WHERE id=offline_orders.owner_user_id),'')"
                    where+=(' AND ' if where else 'WHERE ')+"instr(lower("+expression+"),lower(?))>0";args.append(keyword)
                total=conn.execute('SELECT count(*) FROM offline_orders '+where,args).fetchone()[0]
                number=min(max(1,int(query.get('page',['1'])[0])),max(1,(total+99)//100))
            projection='*'
            if paged:
                projection="id,row_revision,local_order_no,erp_order_no,reference_type,customer_id,owner_user_id,owner_account,owner_name,company_name,contact_name,contact_phone,contact_channel,wechat_id,shop_name,products,total_amount,invoice_status,invoice_type,refunded_at,refund_amount,record_mode,order_date,created_at,updated_at,json_object('company',CASE WHEN json_valid(billing_record) THEN json_extract(billing_record,'$.company') ELSE '' END) AS billing_record"
            if getattr(conn,'dialect','sqlite')=='postgresql':
                projection=projection.replace("json_object('company',","json_build_object('company',").replace(' AS billing_record','::text AS billing_record')
            ordering=list_sort.ordering(conn,(query or {}).get('sortRules',[''])[0],{'date':"COALESCE(NULLIF(order_date,''),created_at)",'owner':'owner_name','customer':'company_name','product':"COALESCE((SELECT group_concat(COALESCE(json_extract(value,'$.info'),json_extract(value,'$.model')),' ') FROM json_each(products)),'')"},('date',))
            rows = conn.execute('SELECT '+projection+' FROM offline_orders ' + where + ' ORDER BY '+ordering+(' LIMIT 100 OFFSET ?' if paged else ''), args+([(number-1)*100] if paged else [])).fetchall()
            customer_ids=list({row['customer_id'] for row in rows})
            customers = {row['id']: row['customer_no'] for row in conn.execute('SELECT id,customer_no FROM offline_customers WHERE id IN ('+','.join('?' for _ in customer_ids)+')',customer_ids)} if customer_ids else {}
            names = {str(row['id']): row for row in owners}
            orders = []
            for row in rows:
                item = self.public(row)  # Version hashes only persisted fields, as in the service workspace.
                item['customer_no'] = customers.get(row['customer_id'], '')
                person = names.get(str(row['owner_user_id']), {})
                item['owner_display_name'] = person.get('name') or row['owner_name']
                item['owner_display_account'] = person.get('account') or row['owner_account']
                orders.append(item)
        return {'owners': owners, 'orders': orders, **({'total':total,'page':number,'pageSize':100} if paged else {})}

    def admin_detail(self, user, ident):
        if user['role']!='admin': raise PermissionError('仅管理员可以查看')
        with self.db() as conn:
            row=conn.execute('SELECT * FROM offline_orders WHERE id=?',(ident,)).fetchone()
            if not row: raise ValueError('订单不存在或已删除')
            item=self.public(row)
            customer=conn.execute('SELECT customer_no FROM offline_customers WHERE id=?',(row['customer_id'],)).fetchone()
            owner=conn.execute('SELECT name,account FROM users WHERE id=?',(row['owner_user_id'],)).fetchone()
            item.update(customer_no=customer['customer_no'] if customer else '',owner_display_name=owner['name'] if owner else row['owner_name'],owner_display_account=owner['account'] if owner else row['owner_account'])
            return item

    def admin_delete(self, user, data):
        if user['role'] != 'admin':
            raise PermissionError('仅管理员可以删除线下订单')
        if data.get('confirm') is not True:
            raise ValueError('请确认删除线下订单')
        ident, version = data.get('id'), data.get('version')
        if not isinstance(ident, str) or not ident or not isinstance(version, str) or not version:
            raise ValueError('订单信息不完整，请重新读取后再删除')
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            concurrency.actor(conn,user)
            row = conn.execute('SELECT * FROM offline_orders WHERE id=?', (ident,)).fetchone()
            if not row:
                raise self.conflict('订单已删除，请重新读取列表')
            if self.version(row) != version:
                raise self.conflict('订单已被客服更新，请重新查看后再删除')
            conn.execute('DELETE FROM offline_orders WHERE id=?', (ident,))
            self.master.audit(conn, 'offlineOrders', ident, user, {}, {
                'action': '永久删除线下订单', 'local_order_no': row['local_order_no'],
                'owner_name': row['owner_name'], 'owner_account': row['owner_account'],
                'company_name': row['company_name'], 'customer_id': row['customer_id']})
        return {'deletedId': ident, 'orderNo': row['local_order_no']}

    def revision(self, conn, user):
        if user['role'] not in ('service', 'admin'):
            return ''
        # Hash content as edits can share a timestamp; scope notifications to the owner.
        payload = [[list(r) for r in conn.execute(f'SELECT {columns} FROM {table} WHERE owner_user_id=? ORDER BY id', (user['id'],))]
                   for table, columns in [('offline_customers', 'id,updated_at,company_name,contact_name,contact_info,contact_channel,source_channel,contact_phone,wechat_id,shop_name,platform_customer_id'),
                                          ('offline_orders', 'id,updated_at,timeline')]]
        return hashlib.sha256(dumps(payload).encode()).hexdigest()

    @staticmethod
    def money(value, previous=None):
        return numeric_values.amount(value, previous=previous)

    def products(self, items, previous=None):
        if not isinstance(items, list) or not 0 <= len(items) <= 30:
            raise ValueError('最多填写30条产品明细')
        result = []
        for index, p in enumerate(items):
            old = previous[index] if previous and index < len(previous) else {}
            if not isinstance(p, dict):
                raise ValueError('产品明细格式不正确')
            if 'info' in p:
                info = str(p.get('info', '')).strip()
                if not info or len(info) > 2000:
                    raise ValueError('请填写产品信息，最多2000字')
                amount = self.money(p.get('amount', ''), old.get('amount'))
                if amount == '':
                    raise ValueError('请填写金额，可填0')
                result.append({'info': info, 'amount': float(amount), 'notes': str(p.get('notes', '')).strip()[:1000]})
                continue
            brand, model = str(p.get('brand', '')).strip(), str(p.get('model', '')).strip()
            if not brand or not model:
                raise ValueError('请填写每条产品的品牌和型号规格')
            try:
                quantity_text = str(p.get('quantity', '')).strip()
                if not re.fullmatch(r'[0-9]{1,9}(?:\.[0-9]{1,3})?', quantity_text): raise ValueError()
                quantity = Decimal(quantity_text)
                if not quantity.is_finite() or not 0 < quantity <= 999999999 or (quantity != quantity.to_integral_value() and quantity != Decimal(str(old.get('quantity', 0)))):
                    raise ValueError()
            except (InvalidOperation, ValueError):
                raise ValueError('数量须为大于0的整数，最多9位')
            price = self.money(p.get('unitPrice', ''), old.get('unitPrice'))
            if price == '':
                raise ValueError('请填写单价，可填0')
            amount = (quantity * Decimal(price)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
            if amount > Decimal('999999999.99'):
                raise ValueError('产品金额过大')
            result.append({'brand': brand[:120], 'model': model[:200], 'quantity': int(quantity) if quantity == quantity.to_integral_value() else float(quantity), 'unitPrice': int(Decimal(price)) if Decimal(price) == Decimal(price).to_integral_value() else float(price),
                           'amount': float(amount), 'notes': str(p.get('notes', '')).strip()[:1000],
                           'product': str(p.get('product', '')).strip()[:120]})  # Retain legacy product names.
        return result

    def billing(self, conn, value, previous, source, validated_proofs=None, user=None):
        if not isinstance(value, dict):
            raise ValueError('收费资料格式不正确')
        legacy_receipt = any(key in value for key in ('customerAmount', 'method', 'reference'))
        result = {key: str(value.get(key, previous.get(key, ''))).strip()[:2000] for key in
                  ('method', 'reference', 'company', 'payer', 'invoiceEntity', 'invoiceDetails')}
        result['customerAmount'] = self.money(value['customerAmount'], previous.get('customerAmount')) if 'customerAmount' in value else previous.get('customerAmount', '')
        # Purchase orders no longer collect repair costs; retain any historical value.
        if 'supplierAmount' in previous:
            result['supplierAmount'] = previous['supplierAmount']
        method = result['method']
        method = {'微信支付':'微信／支付宝支付', '支付宝支付':'微信／支付宝支付', '支付宝':'微信／支付宝支付', '对公收款':'对公支付'}.get(method, method)
        result['method'] = method
        if method=='线上支付' and previous.get('method')!='线上支付':
            raise ValueError('线下订单不再支持选择线上支付')
        if method not in ('', '线上支付', '微信／支付宝支付', '对公支付'):
            raise ValueError('请选择有效收款方式')
        scan_payment = value.get('scanPayment', previous.get('scanPayment') or '否') if method == '对公支付' else ''
        if method == '对公支付' and scan_payment not in ('否', '是'):
            raise ValueError('是否扫码支付请选择是/否')
        result['scanPayment'] = scan_payment
        proofs = value.get('proofs', [])
        if not isinstance(proofs, list) or len(proofs) > 50:
            raise ValueError('最多上传50张凭证')
        result['proofs'] = []
        for proof in proofs:
            if validated_proofs is None and (not isinstance(proof, dict) or not attachments.valid(proof.get('data'))):
                raise ValueError('凭证格式不正确/过大')
            result['proofs'].append({'name': str(proof.get('name', '凭证'))[:100], 'data': proof['data']})
        # Metadata-only legacy clients can still edit old orders without registering a receipt.
        if legacy_receipt and method:
            if method in ('线上支付', '微信／支付宝支付'):
                result['company'] = ''
            elif not result['company']:
                raise ValueError('请选择我司收款主体')
            if method == '对公支付':
                if not result['payer']:
                    raise ValueError('请填写客户／付款公司名称')
                result['reference'] = ''
            elif method == '微信／支付宝支付':
                result['reference'] = ''
                if not result['proofs']: raise ValueError('请上传收款凭证')
            elif not result['reference'] and not result['proofs']:
                raise ValueError('单号和凭证至少提供一项')
        elif legacy_receipt and result['customerAmount'] != '' and 'customerAmount' in value:
            raise ValueError('登记实际收款时请填写收款方式和收款主体')
        for key in ('company', 'invoiceEntity'):
            if result[key]:
                self.master.check_company_access(conn, user, result[key], previous.get(key, ''))
                self.master.billing_entity(conn, result[key], previous.get(key, ''), user)
        result['shopName'] = (str(value.get('shopName', previous.get('shopName', source))).strip()[:2000] if method == '线上支付' else '') if legacy_receipt else previous.get('shopName', '')
        return result

    def refund(self, user, ident, data, expected=''):
        if user['role'] != 'service':
            raise PermissionError('仅所属客服可以登记线下订单退款')
        if data.get('confirm') is not True:
            raise ValueError('请确认订单已完成退款')
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            concurrency.actor(conn, user)
            row = self.owned(conn, 'offline_orders', ident, user)
            # A retry or two simultaneous confirmations must not refund twice.
            if row.get('refunded_at'):
                return self.public(row)
            concurrency.check(row, expected)
            tm = self.now()
            amount = numeric_values.amount(row['total_amount'] if row.get('record_mode') != 'erp' else 0, legacy=True)
            timeline = json.loads(row['timeline'] or '[]')
            timeline.append({'date': tm, 'text': '确认已退款，退款金额：' + amount + '元',
                             'operator': user['name'], 'account': user['account'],
                             'changes': {'refunded_at': {'before': '', 'after': tm},
                                         'refund_amount': {'before': '', 'after': amount}}})
            conn.execute('UPDATE offline_orders SET refunded_at=?,refunded_by=?,refund_amount=?,timeline=?,updated_at=? WHERE id=?',
                         (tm, user['account'], amount, dumps(timeline), tm, ident))
            return self.public(conn.execute('SELECT * FROM offline_orders WHERE id=?', (ident,)).fetchone())

    def save(self, user, data, ident=None, expected='', request_key=''):
        self.authorize(user)
        # Decode/validate incoming attachments before acquiring SQLite's write lock.
        prepared={key:attachments.clean(data[key],label) for key,label in [('contractImages','合同附件'),('invoiceImages','发票凭证')] if key in data}
        validated_proofs=None
        if isinstance(data.get('billingRecord'),dict):
            validated_proofs=attachments.clean(data['billingRecord'].get('proofs',[]),'凭证')
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            concurrency.actor(conn,user)
            if not ident:
                replay_id=concurrency.replay(conn,user,request_key,'/api/offline-orders',data)
                if replay_id:
                    return self.public(concurrency.replay_row(conn,'offline_orders',replay_id))
            old = self.owned(conn, 'offline_orders', ident, user) if ident else None
            if old:
                concurrency.check(old,expected)
            tm = self.now()
            fields = dict(old) if old else {'id': self.make_id('OFF'), 'local_order_no': self.next_number(conn, user['id'], 'x'+tm[:10].replace('-', ''), 3, 'offline_orders', 'local_order_no'),
                'owner_user_id': user['id'], 'owner_account': user['account'], 'owner_name': user['name'],
                'customer_id': '', 'company_name': '', 'contact_name': '', 'contact_channel': '', 'contact_snapshot': '',
                'source_channel': '', 'record_mode': 'products', 'products': '[]', 'erp_order_no': '', 'reference_type': '', 'total_amount': 0,
                'paid_amount': '', 'billing_record': '{}', 'invoice_required': 1, 'invoice_status': 'pending',
                'invoice_type': '', 'invoice_title': '', 'invoice_no': '', 'created_at': tm, 'order_date': tm[:10],
                'invoice_images': '[]', 'platform_customer_id': '', 'contact_phone': '', 'wechat_id': '', 'shop_name': '', 'contract_images': '[]', 'contract_start_date': '', 'contract_end_date': ''}
            mapping = {'platformCustomerId':'platform_customer_id','contactPhone':'contact_phone','wechatId':'wechat_id','shopName':'shop_name','companyName': 'company_name', 'contactName': 'contact_name', 'contactChannel': 'contact_channel',
                'contactSnapshot': 'contact_snapshot', 'sourceChannel': 'source_channel', 'recordMode': 'record_mode',
                'erpOrderNo': 'erp_order_no', 'referenceType': 'reference_type', 'invoiceStatus': 'invoice_status', 'invoiceType': 'invoice_type',
                'invoiceTitle': 'invoice_title', 'invoiceNo': 'invoice_no', 'notes': 'notes', 'orderDate': 'order_date',
                'contractDate': 'contract_date', 'paymentDate': 'payment_date', 'deliveryDate': 'delivery_date'}
            for key, column in mapping.items():
                if key in data:
                    fields[column] = str(data[key] or '').strip()[:4000]
            if 'orderDate' in data:
                value=data['orderDate']
                if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value.strip()): raise ValueError('订单日期请填写有效日期')
                try: date.fromisoformat(value.strip())
                except ValueError: raise ValueError('订单日期请填写有效日期')
                fields['order_date']=value.strip()
            if not old and (fields['erp_order_no'] or fields['reference_type']): raise ValueError('线下订单已移除单号类型，请刷新页面后新建')
            if fields['reference_type'] not in ('', 'erp', 'tracking'):
                raise ValueError('单号类型请选择ERP订单号/快递单号')
            if not old:
                today=date.fromisoformat(tm[:10])
                try: end=today.replace(year=today.year+1)
                except ValueError: end=today.replace(year=today.year+1,day=28)
                fields['contract_start_date']=today.isoformat();fields['contract_end_date']=end.isoformat()
            for key, column in [('contractStartDate', 'contract_start_date'), ('contractEndDate', 'contract_end_date')]:
                if key in data:
                    value = data[key]
                    if not isinstance(value, str): raise ValueError('合同有效期格式不正确')
                    value = value.strip()
                    if value:
                        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value): raise ValueError('合同有效期请填写有效日期')
                        try: date.fromisoformat(value)
                        except ValueError: raise ValueError('合同有效期请填写有效日期')
                    fields[column] = value
            if fields['contract_start_date'] and fields['contract_end_date'] and fields['contract_start_date'] > fields['contract_end_date']:
                raise ValueError('合同结束日期不能早于开始日期')
            for key, column, label in [('contractImages','contract_images','合同附件'),('invoiceImages','invoice_images','发票凭证')]:
                if key in data: fields[column] = dumps(prepared[key])
            if 'invoiceType' in data and fields['invoice_type'] not in ('', '普票', '专票') and (not old or fields['invoice_type'] != old['invoice_type']):
                raise ValueError('发票类型请选择普票/专票')
            channel = fields['contact_channel']
            historical = old and channel in (old['contact_channel'], old['shop_name'] if old['contact_channel']=='店铺' else old['contact_channel']) and fields['shop_name'] == old['shop_name']
            if not channel:
                fields['shop_name'] = ''
                fields['wechat_id'] = ''
            elif channel == '微信':
                fields['shop_name'] = ''
            elif not historical:
                if channel in ('线下','店铺'): raise ValueError('请选择分配给当前客服的店铺渠道')
                self.master.validate_source(conn, user, channel)
                fields['shop_name'] = channel
                fields['wechat_id'] = ''
            if not channel or channel == '微信': fields['platform_customer_id'] = ''
            if len(fields['platform_customer_id']) > 200: raise ValueError('客户 ID 不能超过200字')
            if fields['record_mode'] not in ('products', 'erp'):
                raise ValueError('产品记录方式不正确')
            # Empty details are allowed; omitted products preserve the saved details.
            products = self.products(data.get('products', json.loads(fields['products'] or '[]')), json.loads(old['products'] or '[]') if old else None)
            old_products=json.loads(old['products'] or '[]') if old else []
            for index, product in enumerate(products):
                prior=old_products[index].get('brand','') if index<len(old_products) else ''
                if 'info' not in product: self.master.validate_brand(conn,user,product['brand'],prior)
            fields['products'], fields['record_mode'] = dumps(products), 'products'
            total = sum((Decimal(str(p['amount'])) for p in products), Decimal('0'))
            if total > Decimal('999999999.99'):
                raise ValueError('订单金额过大')
            fields['total_amount'] = float(total)
            previous = json.loads(fields.get('billing_record') or '{}')
            if 'billingRecord' in data:
                billing_previous=previous
                if old and not previous.get('method') and old['customer_payment_method']=='线上支付':
                    billing_previous={**previous,'method':'线上支付'}
                record = self.billing(conn, data['billingRecord'], billing_previous, fields['source_channel'],validated_proofs,user)
                fields['billing_record'] = dumps(record)
                if 'customerAmount' in data['billingRecord']: fields['paid_amount'] = record['customerAmount']
                if 'method' in data['billingRecord']: fields['customer_payment_method'] = record['method']
            receipt=json.loads(fields['billing_record'] or '{}')
            supplied_payer=isinstance(data.get('billingRecord'),dict) and 'payer' in data['billingRecord']
            if not supplied_payer and 'payer' not in previous:
                receipt['payer']=fields['company_name']
            fields['billing_record']=dumps(receipt)
            fields['invoice_status'] = invoice_state(fields['invoice_status'])
            fields['invoice_required'] = int(fields['invoice_status'] != 'none')
            # Resolve within the owner namespace inside the write transaction; concurrent creates cannot duplicate a company.
            name, requested = fields['company_name'], str(data.get('customerId') or '')
            if requested:
                selected = self.owned(conn, 'offline_customers', requested, user)
                if company_key(selected['company_name']) != company_key(name):
                    raise ValueError('公司选择已变化，请重新选择/清空公司关联')
            customer = None
            if name:
                customer = conn.execute('SELECT * FROM offline_customers WHERE owner_user_id=? AND company_key=? AND enabled=1 ORDER BY created_at,id LIMIT 1', (user['id'], company_key(name))).fetchone()
                if not customer:
                    cid = self.make_id('CUS')
                    customer_no = self.next_number(conn, user['id'], 'k', 4, 'offline_customers', 'customer_no')
                    conn.execute('INSERT INTO offline_customers(id,owner_user_id,owner_account,owner_name,company_name,company_key,contact_name,contact_info,contact_channel,source_channel,created_at,updated_at,contact_phone,wechat_id,shop_name,customer_no) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                                 (cid, user['id'], user['account'], user['name'], name, company_key(name), fields['contact_name'], fields['contact_snapshot'], fields['contact_channel'], fields['source_channel'], tm, tm, fields['contact_phone'], fields['wechat_id'], fields['shop_name'], customer_no))
                    conn.execute('UPDATE offline_customers SET platform_customer_id=? WHERE id=?',(fields['platform_customer_id'],cid))
                    customer = conn.execute('SELECT * FROM offline_customers WHERE id=?', (cid,)).fetchone()
                elif not old:
                    # A successfully created order supplies the latest company contact
                    # defaults. This update rolls back if the order cannot be saved.
                    latest = {'contact_name': fields['contact_name'], 'contact_phone': fields['contact_phone'],
                              'contact_channel': fields['contact_channel'], 'wechat_id': fields['wechat_id'],
                              'platform_customer_id': fields['platform_customer_id'], 'shop_name': fields['shop_name'], 'contact_info': fields['contact_snapshot']}
                    if any(customer[key] != value for key, value in latest.items()):
                        conn.execute('UPDATE offline_customers SET ' + ','.join(key+'=?' for key in latest) +
                                     ',updated_at=? WHERE id=? AND owner_user_id=?',
                                     [*latest.values(), tm, customer['id'], user['id']])
            fields['customer_id'] = customer['id'] if customer else ''
            # Editing historical orders does not replace the latest company defaults.
            def audit_value(key, value):
                if key in ('contract_images','invoice_images'):
                    return [{'name': p['name'], 'sha256': hashlib.sha256(p['data'].encode()).hexdigest()} for p in json.loads(value or '[]')]
                if key == 'billing_record':
                    b = json.loads(value or '{}')
                    b['proofs'] = [{'name': p['name'], 'sha256': hashlib.sha256(p['data'].encode()).hexdigest()} for p in b.get('proofs', [])]
                    return b
                return value
            if 'notes' in data and fields.get('notes') and (not old or fields['notes']!=old.get('notes')):
                entries=self.public(old).get('note_entries',[]) if old else []
                entries.append({'id':self.make_id('NOTE'),'text':fields['notes'],'time':tm,'operator':user['account'],'author_id':user['id']})
                fields['note_entries']=dumps(entries)
            changes = {k: {'before': audit_value(k, old.get(k)) if old else None, 'after': audit_value(k, v)}
                       for k, v in fields.items() if k not in ('timeline', 'updated_at', 'row_revision') and (not old or old.get(k) != v)}
            timeline = json.loads(old['timeline'] or '[]') if old else []
            timeline.append({'date': tm, 'text': '修改线下订单' if old else '建立线下订单', 'operator': user['name'],
                             'account': user['account'], 'changes': changes})
            fields.update(timeline=dumps(timeline), updated_at=tm)
            try:
                if old:
                    columns = [k for k in fields if k != 'id']
                    conn.execute('UPDATE offline_orders SET ' + ','.join(k+'=?' for k in columns) + ' WHERE id=?', [fields[k] for k in columns]+[ident])
                else:
                    conn.execute('INSERT INTO offline_orders('+','.join(fields)+') VALUES('+','.join('?' for _ in fields)+')', list(fields.values()))
            except sqlite3.IntegrityError:
                raise ValueError('该ERP订单号/快递单号已被使用，请检查后再保存')
            if not old:
                concurrency.remember(conn,user,request_key,'/api/offline-orders',data,fields['id'])
            return self.public(conn.execute('SELECT * FROM offline_orders WHERE id=?', (fields['id'],)).fetchone())

    def save_note(self,user,ident,data):
        self.authorize(user)
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            concurrency.actor(conn,user)
            old=self.owned(conn,'offline_orders',ident,user)
            concurrency.check(old,data.get('version',''))
            text=str(data.get('text','')).strip()
            if not text or len(text)>4000:raise ValueError('备注需为1至4000字')
            entries=self.public(old).get('note_entries',[])
            tm=self.now();note_id=data.get('noteId')
            if note_id:
                note=next((x for x in entries if x['id']==note_id),None)
                if not note:raise ValueError('备注不存在')
                if str(note.get('author_id'))!=str(user['id']):raise PermissionError('只能修改自己填写的备注')
                note['text']=text;note['edited_at']=tm
            else:entries.append({'id':self.make_id('NOTE'),'text':text,'time':tm,'operator':user['account'],'author_id':user['id']})
            timeline=json.loads(old['timeline'] or '[]')
            timeline.append({'date':tm,'text':'修改订单备注' if note_id else '新增订单备注','operator':user['name'],'account':user['account'],'changes':{'note_entries':{'before':self.public(old).get('note_entries',[]),'after':entries}}})
            conn.execute('UPDATE offline_orders SET note_entries=?,notes=?,timeline=?,updated_at=? WHERE id=?',(dumps(entries),entries[-1]['text'],dumps(timeline),tm,ident))
            return self.public(conn.execute('SELECT * FROM offline_orders WHERE id=?',(ident,)).fetchone())
