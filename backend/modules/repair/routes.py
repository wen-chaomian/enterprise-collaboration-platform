"""repair HTTP operations; existing access and business rules are preserved."""
from core.routing import NOT_HANDLED
from core import refresh_scopes
from modules.repair import service_modules


def get(ctx):
    path = ctx.route()
    if path == '/api/order-labels':
        return ctx.send_json({'ok': False, 'error': '订单文字标签功能已移除'}, 410)
    video_route = ctx.services.re.fullmatch('/api/orders/([^/]+)/videos/([a-f0-9]{32})', path)
    if video_route:
        return ctx.services.order_videos.serve(ctx, ctx.services.SimpleNamespace(DB_PATH=ctx.services.DB_PATH, db=ctx.services.db), *video_route.groups())
    if path == '/api/order-events':
        return ctx.stream_orders()
    if path == '/api/module-sync':
        from core.refresh_scopes import revision
        from urllib.parse import parse_qs,urlsplit
        user=ctx.require_user()
        scope=parse_qs(urlsplit(ctx.path).query).get('scope',[''])[0]
        known={}
        with ctx.services.db() as conn:value=revision(ctx.services,conn,user,scope,known)
        from core.read_cache import renew_view
        renew_view(ctx,user,scope,known)
        return ctx.send_json({'ok':True,'data':{'revision':value}})
    if path == '/api/order-sync':
        user = ctx.require_user({'service', 'repair', 'supplier', 'admin', 'finance', 'cashier', 'purchase', 'research', 'boss', 'tax'})
        with ctx.services.db() as conn:
            revision = ctx.services.order_sync_revision(conn, user)
        return ctx.send_json({'ok': True, 'data': {'revision': revision}})
    if path == '/api/repair-workspace-export':
        user = ctx.require_user({'repair', 'supplier'})
        kind = ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).get('kind', ['repairs'])[0]
        with ctx.services.db() as conn:
            module_user = conn.execute('SELECT * FROM users WHERE id=?', (user['id'],)).fetchone()
        ctx.services.repair_modules.require(module_user or user, 'returns' if kind == 'returns' else 'repair')
        return ctx.send_json({'ok': True, 'data': ctx.services.repair_workspace_export.export(ctx.services, user, kind)})
    if path == '/api/service-users':
        ctx.require_user()
        with ctx.services.db() as conn:
            rows = conn.execute("SELECT name,account FROM users WHERE role='service' AND approved=1 AND enabled=1 ORDER BY name,account").fetchall()
        return ctx.send_json({'ok': True, 'data': [dict(x) for x in rows]})
    if path == '/api/repair-customers':
        user = ctx.require_user({'service'})
        with ctx.services.db() as conn:
            result = ctx.services.repair_customers.read(conn, user, ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query))
        return ctx.send_json({'ok': True, 'data': result})
    if path == '/api/orders/billing-list':
        user = ctx.require_user({'service'})
        with ctx.services.db() as conn:
            result = ctx.services.service_order_pages.billing(ctx.services, conn, user)
        return ctx.send_json({'ok': True, 'data': result})
    if path == '/api/orders/page':
        user = ctx.require_user({'service'})
        with ctx.services.db() as conn:
            conn.execute('BEGIN')
            module_revision = refresh_scopes.revision(ctx.services, conn, user, 'repair') if 'repair' in service_modules.assigned(user) else None
            result = ctx.services.service_order_pages.listing(ctx.services, conn, user, ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query))
            result['moduleRevision'] = module_revision
        return ctx.send_json({'ok': True, 'data': result})
    if path == '/api/orders':
        user = ctx.require_user()
        with ctx.services.db() as conn:
            if user['role'] == 'supplier':
                rows = conn.execute("SELECT * FROM orders WHERE supplier_id=? AND repair_unit_kind!='other' AND status>=0 AND deleted_at='' AND merged_into='' AND updated_at>=datetime('now','-60 days','+8 hours') ORDER BY updated_at DESC LIMIT 500", (user['supplier_id'],)).fetchall()
            elif user['role'] == 'repair':
                rows = conn.execute("SELECT * FROM orders WHERE supplier_id=? AND repair_unit_kind!='other' AND status>=0 AND deleted_at='' AND merged_into='' ORDER BY updated_at DESC LIMIT 500", (user['supplier_id'],)).fetchall()
            else:
                rows = conn.execute('SELECT * FROM orders WHERE merged_into=\'\' AND deleted_at=\'\' ORDER BY urgent DESC,CASE WHEN urgent=1 THEN urgent_at ELSE updated_at END DESC LIMIT 500').fetchall()
            reads = ctx.services.order_messages.reads(conn, user['account'])
        return ctx.send_json({'ok': True, 'data': ctx.list_payload([ctx.services.order_public(x, user['role'], user['account'], reads) for x in rows], 'orders')})
    if path.startswith('/api/orders/by-tracking/'):
        user = ctx.require_user()
        tracking = ctx.services.unquote(path.split('/api/orders/by-tracking/', 1)[1])
        with ctx.services.db() as conn:
            row = ctx.services.tracking_numbers.find_order(conn, tracking)
        if row and user['role'] == 'supplier' and (row['supplier_id'] != user['supplier_id']) and (ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).get('intake') == ['1']):
            name = ctx.intake_transfer_check(row, user)
            return ctx.send_json({'ok': True, 'data': {'intakeTransfer': True, 'trackingNo': tracking, 'targetSupplierName': name, 'version': ctx.services.order_public(row, user['role'], user['account'])['version']}})
        if row and user['role'] in ('supplier', 'repair') and (row['supplier_id'] != user['supplier_id'] or ctx.services.order_kind(row) == 'other'):
            raise PermissionError('无权查看该维修订单')
        return ctx.send_json({'ok': True, 'data': ctx.services.lazy_attachments.compact(ctx.services.order_public(row, user['role'], user['account']), 'orders', row['id']) if row else None})
    if path.startswith('/api/orders/'):
        user = ctx.require_user()
        oid = ctx.services.unquote(path.rsplit('/', 1)[1])
        with ctx.services.db() as conn:
            row = conn.execute('SELECT * FROM orders WHERE id=?', (oid,)).fetchone()
        if row and user['role'] in ('supplier', 'repair') and (row['supplier_id'] != user['supplier_id'] or ctx.services.order_kind(row) == 'other'):
            raise PermissionError('无权查看该维修订单')
        return ctx.send_json({'ok': True, 'data': ctx.services.lazy_attachments.compact(ctx.services.order_public(row, user['role'], user['account']), 'orders', row['id']) if row else None})
    return NOT_HANDLED


def post(ctx):
    path = ctx.route()
    if path == '/api/order-labels':
        return ctx.send_json({'ok': False, 'error': '订单文字标签功能已移除'}, 410)
    video_route = ctx.services.re.fullmatch('/api/orders/([^/]+)/videos', path)
    if video_route:
        return ctx.services.order_videos.upload(ctx, ctx.services.SimpleNamespace(DB_PATH=ctx.services.DB_PATH, db=ctx.services.db), video_route.group(1))
    data = ctx.body()
    user = ctx.require_user()
    if path == '/api/orders/billing-export':
        from shared.repair_export import export_billing
        return ctx.send_json({'ok':True,'data':export_billing(ctx.services,user,data)})
    if path == '/api/orders/intake-transfer':
        return ctx.intake_transfer(data, user)
    message_read = ctx.services.re.fullmatch('/api/orders/([^/]+)/messages-read', path)
    if message_read:
        if user['role'] not in ('service', 'repair', 'supplier'):
            raise PermissionError('无权操作沟通记录')
        with ctx.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            ctx.services.concurrency.actor(conn, user)
            row = conn.execute('SELECT * FROM orders WHERE id=?', (ctx.services.unquote(message_read.group(1)),)).fetchone()
            if not row:
                raise ValueError('工单不存在')
            ctx.services.repair_drafts.authorize(row, user)
            if user['role'] in ('repair', 'supplier') and (row['supplier_id'] != user['supplier_id'] or ctx.services.order_kind(row) == 'other'):
                raise PermissionError('无权查看该维修订单')
            result = ctx.services.order_messages.mark_read(conn, user, row, data)
        return ctx.send_json({'ok': True, 'data': result})
    bind = ctx.services.re.fullmatch('/api/orders/([^/]+)/bind-tracking', path)
    if bind:
        result = ctx.services.repair_drafts.reconcile(ctx.services.SimpleNamespace(db=ctx.services.db, now=ctx.services.now, master=ctx.services.master, order_public=ctx.services.order_public, OrderConflict=ctx.services.OrderConflict), ctx, user, ctx.services.unquote(bind.group(1)), data)
        for key in ('draft', 'existing'):
            if result.get(key):
                result[key] = ctx.services.lazy_attachments.compact(result[key], 'orders', result[key]['id'])
        return ctx.send_json({'ok': True, 'data': result})
    workspace_delete = ctx.services.re.fullmatch('/api/orders/([^/]+)/delete', path)
    if workspace_delete:
        result = ctx.services.order_deletion.delete(ctx.services.SimpleNamespace(DB_PATH=ctx.services.DB_PATH, db=ctx.services.db, master=ctx.services.master, order_version=ctx.services.order_version, OrderConflict=ctx.services.OrderConflict), user, {'confirm': data.get('confirm'), 'orders': [{'id': ctx.services.unquote(workspace_delete.group(1)), 'version': getattr(ctx, 'headers', {}).get('If-Match', '').strip('"')}]}, workspace=True)
        return ctx.send_json({'ok': True, 'data': result})
    if path == '/api/repair-workspace-export':
        kind = data.get('kind')
        with ctx.services.db() as conn:
            module_user = conn.execute('SELECT * FROM users WHERE id=?', (user['id'],)).fetchone()
        if user['role']=='service':
            from modules.repair import service_modules, service_order_pages
            from shared import repair_export
            from urllib.parse import parse_qs
            service_modules.require(module_user or user,('returns' if kind=='returns' else 'repair',))
            if kind=='repairs':
                with ctx.services.db() as conn:
                    ids=service_order_pages.listing(ctx.services,conn,user,parse_qs(str(data.get('query',''))),export_ids=True)
                result=repair_export.export(ctx.services.db,module_user or user,{'ids':ids},ctx.services.now(),ctx.services.repair_cost,ctx.services.supplier_receipt_time)
                return ctx.send_json({'ok':True,'data':result})
        else:
            ctx.services.repair_modules.require(module_user or user, 'returns' if kind == 'returns' else 'repair')
        if kind == 'returns':
            filters = data.get('filters', {})
            if not isinstance(filters, dict):
                raise ValueError('筛选条件不正确')
            from urllib.parse import urlencode
            query = urlencode({k: str(filters.get(k, '')) for k in ('q', 'status', 'supplier', 'dateDirection', 'sortSince', 'sortRules', 'start', 'end')})
            ids = ctx.services.returns.list(user, query, export_ids=True)
        else:
            ids = data.get('ids')
            if ids is None:
                raise ValueError('请提供筛选后的订单列表')
        return ctx.send_json({'ok': True, 'data': ctx.services.repair_workspace_export.export(ctx.services, user, kind, ids)})
    if path == '/api/orders':
        return ctx.create_order(data, user)
    if path.rsplit('/', 1)[-1] in ('flag', 'urgent', 'repair-seen', 'confirm-repair-change', 'dispatch', 'other-progress') and path.startswith('/api/orders/'):
        return ctx.order_operation(path.split('/')[-2], data, user, path.rsplit('/', 1)[-1])
    if path.endswith('/repair-correction'):
        return ctx.submit_inspection(path.split('/')[-2], data, user, correction=True)
    if path.endswith('/inspection'):
        return ctx.submit_inspection(path.split('/')[-2], data, user)
    if path.endswith('/billing'):
        return ctx.save_billing(path.split('/')[-2], data, user)
    if path.endswith(('/confirm-payment', '/approve-external', '/ship', '/complete-external')):
        with ctx.services.db() as conn:
            pending = conn.execute('SELECT fee_reconfirm FROM orders WHERE id=?', (path.split('/')[-2],)).fetchone()
        if pending and pending['fee_reconfirm']:
            raise ValueError('维修报价已变更，请先在完整档案确认最新信息')
    if path.endswith('/confirm-payment'):
        charge = ctx.validate_charge(data)
        return ctx.action_update(path.split('/')[-2], user, {'status': 2, 'payment_confirmed': 1, **charge}, f"客服确认实际收费 ¥{charge['customer_final_fee']}，进入维修", {'service'})
    if path.endswith('/record-charge'):
        charge = ctx.validate_charge(data)
        return ctx.action_update(path.split('/')[-2], user, {'payment_confirmed': 1, **charge}, f"客服补录收款资料 ¥{charge['customer_final_fee']}", {'service'})
    if path.endswith('/ship'):
        with ctx.services.db() as conn:
            shipping = conn.execute('SELECT address FROM orders WHERE id=?', (path.split('/')[-2],)).fetchone()
        if not shipping or not str(shipping['address'] or '').strip():
            raise ValueError('寄出前请先补录客户姓名、电话和寄回地址')
        return ctx.action_update(path.split('/')[-2], user, {'status': 4}, '客服确认已给客户发货并告知客户，工单完结', {'service'})
    if path.endswith('/assign-supplier'):
        if not data.get('supplierOutTracking'):
            raise ValueError('请填写寄往供应商的快递单号')
        supplier_id = data.get('supplierId', 'GD001')
        supplier_name = ctx.services.master.units().get(supplier_id)
        if not supplier_name or ctx.services.master.unit_kind(supplier_id) != 'supplier':
            raise ValueError('请选择实际维修单位；其他供应商请通过客服编辑订单登记并推进')
        fields = {'status': 7, 'repair_mode': 'external', 'supplier_id': supplier_id, 'supplier_name': supplier_name, 'supplier_out_tracking': data['supplierOutTracking']}
        if str(data.get('address', '')).strip():
            fields['address'] = str(data['address']).strip()
        return ctx.action_update(path.split('/')[-2], user, fields, f'客服已寄往{supplier_name}，等待供应商收件', {'service'})
    if path.endswith('/supplier-receive'):
        row = ctx.ensure_supplier_order(path.split('/')[-2], user)
        if row['status'] != 7:
            raise ValueError('该工单已经确认收件，请勿重复提交')
        return ctx.action_update(path.split('/')[-2], user, {'status': 8, 'supplier_received_at': ctx.services.now(), **({'cod_amount': ctx.services.validate_optional_amount(data['codAmount'])} if 'codAmount' in data else {})}, '供应商已确认收件，开始检测', {'supplier'})
    if path.endswith('/supplier-quote'):
        return ctx.submit_inspection(path.split('/')[-2], data, user)
    if path.endswith('/approve-external'):
        charge = ctx.validate_charge(data)
        return ctx.action_update(path.split('/')[-2], user, {'status': 10, 'payment_confirmed': 1, **charge}, f"客服已确认客户维修收费 ¥{charge['customer_final_fee']}，并授权供应商维修", {'service'})
    if path.startswith('/api/orders/') and path.endswith('/supplier-return-tracking'):
        return ctx.correct_supplier_return_tracking(path.split('/')[-2], data, user)
    if path.endswith('/supplier-complete'):
        ctx.ensure_supplier_order(path.split('/')[-2], user)
        resolution = str(data.get('resolution', ''))
        if resolution not in ('', 'unrepaired_returned', 'unrepaired_no_return'):
            raise ValueError('处理方式不正确')
        tracking = str(data.get('returnTracking', '')).strip()
        if resolution != 'unrepaired_no_return' and (not tracking):
            raise ValueError('请填写寄回客户单号')
        if resolution == 'unrepaired_no_return' and data.get('confirmed') is not True:
            raise ValueError('请确认客户无需寄回')
        fields = {'status': 11, 'supplier_resolution': resolution, 'supplier_return_tracking': tracking if resolution != 'unrepaired_no_return' else ''}
        result = {'unrepaired_returned': '未维修，已退回', 'unrepaired_no_return': '未维修，无需寄回'}.get(resolution)
        if result:
            fields['supplier_result'] = result
        return ctx.action_update(path.split('/')[-2], user, fields, ('供应商' + result if result else '供应商维修完成并已寄回客户') + '，等待客服确认完结', {'supplier'})
    if path.endswith('/supplier-ready'):
        row = ctx.ensure_supplier_order(path.split('/')[-2], user)
        if row['status'] != 10:
            raise ValueError('维修完成状态已经提交，请勿重复操作')
        result = str(data.get('result', '')).strip()
        if not result:
            result = row['supplier_result'] or '维修完成'
        return ctx.action_update(path.split('/')[-2], user, {'status': 9, 'supplier_result': result}, '供应商已完成维修，客户地址缺失，等待客服补录', {'supplier'})
    if path.endswith('/complete-external'):
        return ctx.action_update(path.split('/')[-2], user, {'status': 4}, '客服确认外修工单已处理完成，订单完结', {'service'})
    return NOT_HANDLED


def put(ctx):
    path = ctx.route()
    user = ctx.require_user()
    data = ctx.body()
    if path.startswith('/api/admin/') and 'expectedRevision' not in data:
        data['expectedRevision'] = getattr(ctx, 'headers', {}).get('If-Match', '')
    if not path.startswith('/api/orders/'):
        raise ValueError('接口不存在')
    oid = ctx.services.unquote(path.rsplit('/', 1)[1])
    return ctx.action_update(oid, user, {}, '', prepare=lambda conn: ctx.prepare_order_update(conn, oid, data, user))
    return NOT_HANDLED
