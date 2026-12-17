"""payments HTTP operations; existing access and business rules are preserved."""
from core.routing import NOT_HANDLED


def get(ctx):
    path = ctx.route()
    if path in ('/api/finance-orders/offline_orders','/api/finance-orders/offline-archive'):
        from modules.payments import finance_offline
        user=ctx.require_user()
        ident=ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).get('id',[''])[0]
        result=finance_offline.archive(ctx.services,user,ident) if path.endswith('offline-archive') else finance_offline.handle(ctx.services,user)
        return ctx.send_json({'ok':True,'data':result})
    if path == '/api/finance-orders/repair-archive':
        return ctx.send_json({'ok': True, 'data': ctx.services.finance_orders.repair_archive(ctx.services, ctx.require_user(), ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).get('id', [''])[0])})
    repair_video = ctx.services.re.fullmatch('/api/finance-orders/repairs/([^/]+)/videos/([a-f0-9]{32})', path)
    if repair_video:
        return ctx.services.order_videos.serve(ctx, ctx.services.SimpleNamespace(DB_PATH=ctx.services.DB_PATH, db=ctx.services.db), *repair_video.groups(), finance=True)
    if path == '/api/finance-orders/return-archive':
        return ctx.send_json({'ok': True, 'data': ctx.services.finance_orders.return_archive(ctx.services, ctx.require_user(), ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).get('id', [''])[0])})
    finance_video = ctx.services.re.fullmatch('/api/finance-orders/returns/([^/]+)/videos/([a-f0-9]{32})', path)
    if finance_video:
        return ctx.services.order_videos.serve(ctx, ctx.services.SimpleNamespace(DB_PATH=ctx.services.DB_PATH, db=ctx.services.db), *finance_video.groups(), returns=True, finance=True)
    if path == '/api/finance-orders/repair-proofs':
        return ctx.send_json({'ok': True, 'data': ctx.services.finance_orders.proofs(ctx.services, ctx.require_user(), ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).get('id', [''])[0])})
    if path in ('/api/finance-orders/repair_orders', '/api/finance-orders/return_orders'):
        return ctx.send_json({'ok': True, 'data': ctx.services.finance_orders.handle(ctx.services, ctx.require_user(), path.rsplit('/', 1)[1])})
    if path == '/api/payment-requests':
        user = ctx.require_user(ctx.services.payment_workflow.ROLES)
        return ctx.send_json({'ok': True, 'data': ctx.list_payload(ctx.services.payment_workflow.listing(ctx.services, user, ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).get('trash', [''])[0] == '1'), 'payment_requests')})
    if path == '/api/payment-master-data':
        user = ctx.require_user(ctx.services.payment_workflow.ROLES)
        if user['role'] == 'finance' and (not set(ctx.services.finance_tasks.assigned(user)).intersection(('payments', 'units'))):
            raise ctx.services.finance_tasks.AccessDenied('管理员未分配此财务模块')
        with ctx.services.db() as conn:
            suppliers = conn.execute("SELECT * FROM payment_suppliers WHERE deleted_at='' ORDER BY enabled DESC,name").fetchall()
            accounts = conn.execute("SELECT * FROM supplier_accounts WHERE deleted_at='' ORDER BY created_at DESC,rowid DESC").fetchall()
            companies = conn.execute('SELECT * FROM company_entities ORDER BY enabled DESC,name').fetchall()
        account_map = {}
        for item in accounts:
            account_map.setdefault(item['supplier_id'], []).append({**dict(item), 'version': ctx.services.concurrency.version(item)})
        supplier_data = []
        for item in suppliers:
            value = dict(item)
            value['version'] = ctx.services.concurrency.version(item)
            value['enabled'] = bool(value['enabled'])
            value['accounts'] = account_map.get(value['id'], [])
            supplier_data.append(value)
        company_data = []
        for item in companies:
            value = dict(item)
            value['version'] = ctx.services.concurrency.version(item)
            value['enabled'] = bool(value['enabled'] and value['after_sales_enabled'])
            company_data.append(value)
        return ctx.send_json({'ok': True, 'data': {'suppliers': supplier_data, 'companies': company_data, 'role': user['role']}})
    if path == '/api/settings/payment':
        ctx.require_user({'service', 'admin'})
        with ctx.services.db() as conn:
            rows = conn.execute("SELECT key,value FROM system_settings WHERE key IN ('payment_methods','collection_entities')").fetchall()
        values = {x['key']: ctx.services.json_load(x['value'], []) for x in rows}
        return ctx.send_json({'ok': True, 'data': {'paymentMethods': values.get('payment_methods', []), 'collectionEntities': values.get('collection_entities', [])}})
    if path == '/api/refunds':
        user = ctx.require_user({'service', 'finance', 'cashier', 'admin'})
        with ctx.services.db() as conn:
            rows = conn.execute('SELECT * FROM refunds WHERE created_by=? ORDER BY created_at DESC', (user['account'],)).fetchall() if user['role'] == 'service' else conn.execute('SELECT * FROM refunds ORDER BY created_at DESC').fetchall()
        return ctx.send_json({'ok': True, 'data': ctx.list_payload([{**dict(x), 'version': ctx.services.concurrency.version(x), 'proofImages': ctx.services.json_load(x['proof_images'], [])} for x in rows], 'refunds')})
    return NOT_HANDLED


def post(ctx):
    path = ctx.route()
    if path == '/api/finance-orders/offline_orders/export':
        from modules.payments import finance_offline
        return ctx.send_json({'ok':True,'data':finance_offline.handle(ctx.services,ctx.require_user(),ctx.body().get('ids'),export=True)})
    if path in ('/api/finance-orders/repair_orders/export', '/api/finance-orders/return_orders/export'):
        return ctx.send_json({'ok': True, 'data': ctx.services.finance_orders.handle(ctx.services, ctx.require_user(), path.split('/')[3], ctx.body().get('ids'), export=True)})
    data = ctx.body()
    user = ctx.require_user()
    if path == '/api/payment-workspace-export':
        ctx.services.finance_tasks.require(user, 'units' if data.get('kind') == 'suppliers' else 'payments')
        return ctx.send_json({'ok': True, 'data': ctx.services.payment_export.export(ctx.services, user, data)})
    if path == '/api/payment-requests':
        return ctx.send_json({'ok': True, 'data': ctx.services.payment_workflow.save(ctx.services, user, data, key=getattr(ctx, 'headers', {}).get('Idempotency-Key', ''))})
    if path == '/api/payment-suppliers':
        if user['role'] not in ('purchase', 'finance', 'admin'):
            raise PermissionError('仅采购和财务可以维护供应商资料')
        name = str(data.get('name', '')).strip()
        if not name:
            raise ValueError('请填写供应商名称')
        accounts = data.get('accounts', [])
        if not isinstance(accounts, list) or len(accounts) > 100:
            raise ValueError('收款账户最多100个')
        accounts = [ctx.services.payment_units.validate_account(a) for a in accounts]
        supplier_type = ctx.services.payment_units.supplier_type(data.get('supplierType'))
        sid = ctx.services.make_id('SUP')
        tm = ctx.services.now()
        with ctx.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            ctx.services.concurrency.actor(conn, user)
            try:
                conn.execute('INSERT INTO payment_suppliers(id,name,location,contact,phone,tax_type,invoice_type,invoice_markup,settlement_method,notes,enabled,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)', (sid, name, str(data.get('location', '')).strip(), str(data.get('contact', '')).strip(), str(data.get('phone', '')).strip(), str(data.get('taxType', '')).strip(), str(data.get('invoiceType', '')).strip(), str(data.get('invoiceMarkup', '')).strip(), str(data.get('settlementMethod', '')).strip(), str(data.get('notes', '')).strip(), 1, tm, tm))
            except ctx.services.sqlite3.IntegrityError:
                raise ValueError('供应商名称已经存在')
            conn.execute('UPDATE payment_suppliers SET supplier_type=? WHERE id=?', (supplier_type, sid))
            for account in accounts:
                aid = ctx.services.make_id('ACC')
                conn.execute('INSERT INTO supplier_accounts(id,supplier_id,account_name,bank_name,bank_branch,account_no,company_type,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)', (aid, sid, account['accountName'], account['bankName'], account['bankBranch'], account['accountNo'], account['companyType'], tm, tm))
                ctx.services.master.audit(conn, 'supplier_accounts', aid, user, {}, dict(conn.execute('SELECT * FROM supplier_accounts WHERE id=?', (aid,)).fetchone()))
            row = conn.execute('SELECT * FROM payment_suppliers WHERE id=?', (sid,)).fetchone()
            ctx.services.master.audit(conn, 'payment_suppliers', sid, user, {}, dict(row))
        return ctx.send_json({'ok': True, 'data': dict(row)})
    if path == '/api/supplier-accounts':
        if user['role'] not in ('purchase', 'finance', 'admin'):
            raise PermissionError('仅采购和财务可以维护供应商账户')
        ctx.services.payment_units.validate_account(data)
        sid = str(data.get('supplierId', '')).strip()
        account_name = str(data.get('accountName', '')).strip()
        account_no = str(data.get('accountNo', '')).strip()
        if not sid or not account_name or (not account_no):
            raise ValueError('请填写供应商、账户名称和账号')
        aid = ctx.services.make_id('ACC')
        tm = ctx.services.now()
        is_default = 1 if data.get('isDefault') else 0
        with ctx.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            ctx.services.concurrency.actor(conn, user)
            if not conn.execute("SELECT 1 FROM payment_suppliers WHERE id=? AND deleted_at=''", (sid,)).fetchone():
                raise ValueError('供应商不存在')
            if is_default:
                conn.execute('UPDATE supplier_accounts SET is_default=0 WHERE supplier_id=?', (sid,))
            conn.execute('INSERT INTO supplier_accounts(id,supplier_id,account_name,bank_name,bank_branch,account_no,company_type,is_default,enabled,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)', (aid, sid, account_name, str(data.get('bankName', '')).strip(), str(data.get('bankBranch', '')).strip(), account_no, data.get('companyType', '小规模'), is_default, 1, tm, tm))
            row = conn.execute('SELECT * FROM supplier_accounts WHERE id=?', (aid,)).fetchone()
            ctx.services.master.audit(conn, 'supplier_accounts', aid, user, {}, dict(row))
        return ctx.send_json({'ok': True, 'data': dict(row)})
    if path == '/api/company-entities':
        if user['role'] not in ('finance', 'admin'):
            raise PermissionError('仅财务可以维护公司主体')
        name = str(data.get('name', '')).strip()
        if not name:
            raise ValueError('请填写公司主体全称')
        cid = ctx.services.make_id('CO')
        tm = ctx.services.now()
        with ctx.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            ctx.services.concurrency.actor(conn, user)
            try:
                conn.execute('INSERT INTO company_entities(id,name,short_name,tax_no,bank_name,bank_account,address_phone,notes,enabled,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)', (cid, name, str(data.get('shortName', '')).strip(), str(data.get('taxNo', '')).strip(), str(data.get('bankName', '')).strip(), str(data.get('bankAccount', '')).strip(), str(data.get('addressPhone', '')).strip(), str(data.get('notes', '')).strip(), 1, tm, tm))
            except ctx.services.sqlite3.IntegrityError:
                raise ValueError('公司主体名称已经存在')
            row = conn.execute('SELECT * FROM company_entities WHERE id=?', (cid,)).fetchone()
            conn.execute('UPDATE company_entities SET after_sales_enabled=1 WHERE id=?', (cid,))
            row = conn.execute('SELECT * FROM company_entities WHERE id=?', (cid,)).fetchone()
            ctx.services.master.audit(conn, 'company_entities', cid, user, {}, dict(row))
        return ctx.send_json({'ok': True, 'data': dict(row)})
    if path == '/api/admin/settings/payment':
        if user['role'] != 'admin':
            raise PermissionError('仅管理员可以维护收款配置')
        methods = [str(x).strip() for x in data.get('paymentMethods', []) if str(x).strip()]
        entities = [str(x).strip() for x in data.get('collectionEntities', []) if str(x).strip()]
        if not methods or not entities:
            raise ValueError('收款方式和收款主体至少各保留一项')
        with ctx.services.db() as conn:
            conn.execute("INSERT INTO system_settings(key,value) VALUES('payment_methods',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (ctx.services.json.dumps(methods, ensure_ascii=False),))
            conn.execute("INSERT INTO system_settings(key,value) VALUES('collection_entities',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (ctx.services.json.dumps(entities, ensure_ascii=False),))
        return ctx.send_json({'ok': True, 'data': {'paymentMethods': methods, 'collectionEntities': entities}})
    if path == '/api/refunds':
        if user['role'] != 'service':
            raise PermissionError('仅客服可以提交退款申请')
        refund_type = str(data.get('refundType', '')).strip()
        amount = str(data.get('amount', '')).strip()
        reason = str(data.get('reason', '')).strip()
        payee = str(data.get('payeeInfo', '')).strip()
        images = data.get('proofImages', [])
        if refund_type not in ('客户退差价', '客户退运费', '供应商下单付款', '其他付款') or not reason or (not payee):
            raise ValueError('请完整填写申请类型、付款说明和收款信息')
        try:
            amount = ctx.services.numeric_values.amount(amount, positive=True)
        except Exception:
            raise ValueError('退款金额须为大于0的整数')
        if not isinstance(images, list) or not images or len(images) > 50:
            raise ValueError('请上传1至50张付款申请凭证')
        cleaned = []
        for image in images:
            image_data = str(image.get('data', '')) if isinstance(image, dict) else ''
            if not ctx.services.media_attachments.valid(image_data):
                raise ValueError('退款凭证图片格式不正确/过大')
            cleaned.append({'name': str(image.get('name', '退款凭证'))[:100], 'data': image_data})
        rid = ctx.services.make_id('RF')
        tm = ctx.services.now()
        with ctx.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            ctx.services.concurrency.actor(conn, user)
            request_key = getattr(ctx, 'headers', {}).get('Idempotency-Key', '')
            replay_id = ctx.services.concurrency.replay(conn, user, request_key, path, data)
            if replay_id:
                row = ctx.services.concurrency.replay_row(conn, 'refunds', replay_id)
                raise ctx.services.concurrency.Replayed({**dict(row), 'version': ctx.services.concurrency.version(row), 'proofImages': ctx.services.json_load(row['proof_images'], [])})
            conn.execute('INSERT INTO refunds(id,refund_type,amount,reason,payee_info,tracking_no,proof_images,status,created_by,created_name,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)', (rid, refund_type, amount, reason, payee, str(data.get('trackingNo', '')).strip(), ctx.services.json.dumps(cleaned, ensure_ascii=False), 'pending', user['account'], user['name'], tm, tm))
            row = conn.execute('SELECT * FROM refunds WHERE id=?', (rid,)).fetchone()
            ctx.services.concurrency.remember(conn, user, request_key, path, data, rid)
        return ctx.send_json({'ok': True, 'data': {**dict(row), 'proofImages': cleaned}})
    return NOT_HANDLED


def put(ctx):
    path = ctx.route()
    user = ctx.require_user()
    data = ctx.body()
    if path.startswith('/api/admin/') and 'expectedRevision' not in data:
        data['expectedRevision'] = getattr(ctx, 'headers', {}).get('If-Match', '')
    if path.startswith('/api/payment-requests/'):
        return ctx.send_json({'ok': True, 'data': ctx.services.payment_workflow.save(ctx.services, user, data, ctx.services.unquote(path.rsplit('/', 1)[1]), getattr(ctx, 'headers', {}).get('If-Match', '').strip(chr(34)))})
    if path == '/api/payment-suppliers/batch-type':
        if user['role'] not in ('purchase', 'finance', 'admin'):
            raise PermissionError('无权维护供应商')
        kind = ctx.services.payment_units.supplier_type(data.get('supplierType'))
        items = data.get('items', [])
        if not kind or not isinstance(items, list) or not 1 <= len(items) <= 100:
            raise ValueError('请选择供应商和类型，每次最多100家')
        with ctx.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            ctx.services.concurrency.actor(conn, user)
            for item in items:
                if not isinstance(item, dict):
                    raise ValueError('供应商选择无效')
                row = conn.execute("SELECT * FROM payment_suppliers WHERE id=? AND deleted_at=''", (item.get('id'),)).fetchone()
                if not row:
                    raise ValueError('供应商不存在或已删除，请刷新后重试')
                ctx.services.concurrency.check(row, item.get('version', ''))
                conn.execute('UPDATE payment_suppliers SET supplier_type=?,updated_at=? WHERE id=?', (kind, ctx.services.now(), row['id']))
                updated = conn.execute('SELECT * FROM payment_suppliers WHERE id=?', (row['id'],)).fetchone()
                ctx.services.master.audit(conn, 'payment_suppliers', row['id'], user, dict(row), dict(updated))
        return ctx.send_json({'ok': True, 'data': {}})
    if path.startswith('/api/payment-suppliers/'):
        if user['role'] not in ('purchase', 'finance', 'admin'):
            raise PermissionError('仅采购和财务可以维护供应商资料')
        sid = ctx.services.unquote(path.rsplit('/', 1)[1])
        allowed = {}
        if data.get('action') == 'delete':
            allowed.update(deleted_at=ctx.services.now(), enabled=0)
        if 'supplierType' in data:
            allowed['supplier_type'] = ctx.services.payment_units.supplier_type(data['supplierType'])
        mapping = {'name': 'name', 'location': 'location', 'contact': 'contact', 'phone': 'phone', 'taxType': 'tax_type', 'invoiceType': 'invoice_type', 'invoiceMarkup': 'invoice_markup', 'settlementMethod': 'settlement_method', 'notes': 'notes'}
        for key, column in mapping.items():
            if key in data:
                allowed[column] = data[key]
        if 'enabled' in data:
            enabled = data['enabled']
            if type(enabled) not in (bool, int) or enabled not in (0, 1):
                raise ValueError('启停状态不正确')
            allowed['enabled'] = int(enabled)
        if not allowed:
            raise ValueError('没有需要修改的供应商资料')
        if any((not str(allowed[k]).strip() for k in ('name',) if k in allowed)):
            raise ValueError('名称/账号不能为空')
        allowed['updated_at'] = ctx.services.now()
        with ctx.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            ctx.services.concurrency.actor(conn, user)
            current_record = conn.execute("SELECT * FROM payment_suppliers WHERE id=? AND deleted_at=''", (sid,)).fetchone()
            if not current_record:
                raise ValueError('记录不存在')
            ctx.check_order_version(current_record)
            sets = ','.join((f'{key}=?' for key in allowed))
            try:
                conn.execute(f'UPDATE payment_suppliers SET {sets} WHERE id=?', (*allowed.values(), sid))
            except ctx.services.sqlite3.IntegrityError:
                raise ValueError('供应商名称已经存在')
            row = conn.execute('SELECT * FROM payment_suppliers WHERE id=?', (sid,)).fetchone()
            ctx.services.master.audit(conn, 'payment_suppliers', sid, user, dict(current_record), dict(row))
        if not row:
            raise ValueError('供应商不存在')
        return ctx.send_json({'ok': True, 'data': {**dict(row), 'version': ctx.services.concurrency.version(row)}})
    if path.startswith('/api/supplier-accounts/'):
        if user['role'] not in ('purchase', 'finance', 'admin'):
            raise PermissionError('仅采购和财务可以维护供应商账户')
        aid = ctx.services.unquote(path.rsplit('/', 1)[1])
        allowed = {}
        mapping = {'accountName': 'account_name', 'bankName': 'bank_name', 'bankBranch': 'bank_branch', 'accountNo': 'account_no', 'companyType': 'company_type', 'isDefault': 'is_default', 'enabled': 'enabled'}
        for key, column in mapping.items():
            if key in data:
                allowed[column] = 1 if key in ('isDefault', 'enabled') and data[key] else 0 if key in ('isDefault', 'enabled') else data[key]
        if data.get('action') == 'delete':
            allowed = {'deleted_at': ctx.services.now(), 'enabled': 0}
        if not allowed:
            raise ValueError('没有需要修改的账户资料')
        if any((not str(allowed[k]).strip() for k in ('account_name', 'account_no') if k in allowed)):
            raise ValueError('名称/账号不能为空')
        allowed['updated_at'] = ctx.services.now()
        with ctx.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            ctx.services.concurrency.actor(conn, user)
            current_record = conn.execute('SELECT * FROM supplier_accounts WHERE id=?', (aid,)).fetchone()
            if not current_record or current_record['deleted_at']:
                raise ValueError('账户不存在或已删除')
            ctx.check_order_version(current_record)
            if data.get('action') != 'delete':
                ctx.services.payment_units.validate_account({key: allowed.get(col, current_record[col]) for key, col in {'accountName': 'account_name', 'bankName': 'bank_name', 'bankBranch': 'bank_branch', 'accountNo': 'account_no', 'companyType': 'company_type'}.items()})
            current = conn.execute('SELECT supplier_id FROM supplier_accounts WHERE id=?', (aid,)).fetchone()
            if not current:
                raise ValueError('供应商账户不存在')
            if allowed.get('is_default') == 1:
                conn.execute('UPDATE supplier_accounts SET is_default=0 WHERE supplier_id=?', (current['supplier_id'],))
            sets = ','.join((f'{key}=?' for key in allowed))
            conn.execute(f'UPDATE supplier_accounts SET {sets} WHERE id=?', (*allowed.values(), aid))
            row = conn.execute('SELECT * FROM supplier_accounts WHERE id=?', (aid,)).fetchone()
            ctx.services.master.audit(conn, 'supplier_accounts', aid, user, dict(current_record), dict(row))
        return ctx.send_json({'ok': True, 'data': {**dict(row), 'version': ctx.services.concurrency.version(row)}})
    if path.startswith('/api/company-entities/'):
        if user['role'] not in ('finance', 'admin'):
            raise PermissionError('仅财务可以维护公司主体')
        cid = ctx.services.unquote(path.rsplit('/', 1)[1])
        allowed = {}
        if data.get('action') == 'delete':
            allowed.update(deleted_at=ctx.services.now(), enabled=0)
        if 'supplierType' in data:
            allowed['supplier_type'] = ctx.services.payment_units.supplier_type(data['supplierType'])
        mapping = {'name': 'name', 'shortName': 'short_name', 'taxNo': 'tax_no', 'bankName': 'bank_name', 'bankAccount': 'bank_account', 'addressPhone': 'address_phone', 'notes': 'notes', 'enabled': 'enabled'}
        for key, column in mapping.items():
            if key in data:
                allowed[column] = data[key]
        if 'enabled' in data:
            if type(data['enabled']) is not bool:
                raise ValueError('启停状态不正确')
            allowed['enabled'] = int(data['enabled'])
            allowed['after_sales_enabled'] = int(data['enabled'])
        if not allowed:
            raise ValueError('没有需要修改的公司资料')
        if any((not str(allowed[k]).strip() for k in ('name',) if k in allowed)):
            raise ValueError('名称/账号不能为空')
        allowed['updated_at'] = ctx.services.now()
        with ctx.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            ctx.services.concurrency.actor(conn, user)
            current_record = conn.execute('SELECT * FROM company_entities WHERE id=?', (cid,)).fetchone()
            if not current_record:
                raise ValueError('记录不存在')
            ctx.check_order_version(current_record)
            sets = ','.join((f'{key}=?' for key in allowed))
            try:
                conn.execute(f'UPDATE company_entities SET {sets} WHERE id=?', (*allowed.values(), cid))
            except ctx.services.sqlite3.IntegrityError:
                raise ValueError('公司主体名称已经存在')
            ctx.services.master.bump(conn)
            row = conn.execute('SELECT * FROM company_entities WHERE id=?', (cid,)).fetchone()
            ctx.services.master.audit(conn, 'company_entities', cid, user, dict(current_record), dict(row))
        if not row:
            raise ValueError('公司主体不存在')
        return ctx.send_json({'ok': True, 'data': {**dict(row), 'version': ctx.services.concurrency.version(row)}})
    if path.startswith('/api/refunds/'):
        rid = ctx.services.unquote(path.rsplit('/', 1)[1])
        status = str(data.get('status', ''))
        with ctx.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            ctx.services.concurrency.actor(conn, user)
            row = conn.execute('SELECT * FROM refunds WHERE id=?', (rid,)).fetchone()
            if not row:
                raise ValueError('款项申请不存在')
            ctx.check_order_version(row)
            tm = ctx.services.now()
            note = str(data.get('financeNote', '')).strip()
            if status in ('approved', 'rejected'):
                if user['role'] not in ('finance', 'admin'):
                    raise PermissionError('仅财务/管理员可审核款项申请')
                if row['status'] != 'pending':
                    raise ValueError('该款项申请已经审核')
                conn.execute('UPDATE refunds SET status=?,finance_note=?,audit_by=?,audit_at=?,processed_by=?,updated_at=? WHERE id=?', (status, note, user['account'], tm, user['account'], tm, rid))
            elif status in ('scheduled', 'paid'):
                if user['role'] not in ('cashier', 'admin'):
                    raise PermissionError('仅出纳/管理员可以排款和确认付款')
                if status == 'scheduled' and row['status'] != 'approved':
                    raise ValueError('只能对财务已审核的申请排款')
                if status == 'paid' and row['status'] not in ('approved', 'scheduled'):
                    raise ValueError('当前状态不能确认付款')
                pay_date = str(data.get('plannedPayDate', '')).strip() if status == 'scheduled' else row['planned_pay_date']
                conn.execute('UPDATE refunds SET status=?,planned_pay_date=?,finance_note=?,payment_by=?,payment_at=?,processed_by=?,updated_at=? WHERE id=?', (status, pay_date, note, user['account'], tm if status == 'paid' else '', user['account'], tm, rid))
            else:
                raise ValueError('款项处理状态不正确')
            row = conn.execute('SELECT * FROM refunds WHERE id=?', (rid,)).fetchone()
        return ctx.send_json({'ok': True, 'data': {**dict(row), 'version': ctx.services.concurrency.version(row), 'proofImages': ctx.services.json_load(row['proof_images'], [])}})
    return NOT_HANDLED
