"""admin HTTP operations; existing access and business rules are preserved."""
from core.routing import NOT_HANDLED


def get(ctx):
    path = ctx.route()
    backup_route = ctx.services.re.fullmatch('/api/admin/backups/([a-f0-9]{32})(/download)?', path)
    if backup_route:
        ctx.require_user({'admin'})
        ident, download = backup_route.groups()
        if download:
            return ctx.services.DATA_BACKUPS.serve(ctx, ident)
        return ctx.send_json({'ok': True, 'data': ctx.services.DATA_BACKUPS.status(ident)})
    if path in ('/api/update-logs', '/api/admin/update-logs'):
        return ctx.send_json({'ok': True, 'data': ctx.services.update_logs.UpdateLogs(ctx.services.db, ctx.services.now, ctx.services.OrderConflict).list(ctx.require_user(), admin=path.startswith('/api/admin/'))})
    if path in ('/api/workspace-config', '/api/admin/catalog'):
        user = ctx.require_user({'admin'} if path.endswith('/catalog') else {'admin', 'service', 'repair', 'supplier'})
        return ctx.send_json({'ok': True, 'data': ctx.services.master.snapshot(user, admin=path.endswith('/catalog'))})
    if path == '/api/health':
        return ctx.send_json({'ok': True, 'time': ctx.services.now()})
    if path == '/api/admin/overview':
        return ctx.send_json({'ok': True, 'data': ctx.services.admin_loading.stats(ctx.services, ctx.require_user({'admin'}))})
    if path == '/api/admin/orders/page':
        return ctx.send_json({'ok': True, 'data': ctx.services.admin_loading.repair_page(ctx.services, ctx.require_user({'admin'}), ctx.services.urlparse(ctx.path).query)})
    if path == '/api/admin/offline-orders/detail':
        item = ctx.services.offline.admin_detail(ctx.require_user({'admin'}), ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).get('id', [''])[0])
        return ctx.send_json({'ok': True, 'data': ctx.services.lazy_attachments.compact(item, 'offline_orders', item['id'])})
    if path == '/api/admin/offline-orders':
        user = ctx.require_user({'admin'})
        owner = ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).get('ownerId', [''])[0]
        result = ctx.services.offline.admin_list(user, owner, ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query))
        result['orders'] = ctx.list_payload(result['orders'], 'offline_orders')
        return ctx.send_json({'ok': True, 'data': result})
    if path == '/api/admin/orders/delete':
        ctx.require_user({'admin'})
        return ctx.send_json({'ok': False, 'message': '删除订单仅支持POST请求'}, 405)
    if path == '/api/admin/users':
        user = ctx.require_user({'admin'})
        return ctx.send_json({'ok': True, 'data': ctx.services.master.snapshot(user, admin=True)['users']})
    if path == '/api/directory':
        ctx.require_user({'service', 'admin'})
        with ctx.services.db() as conn:
            rows = conn.execute("SELECT name,role,supplier_id,enabled FROM users WHERE role IN ('service','repair','supplier') ORDER BY role,name").fetchall()
        return ctx.send_json({'ok': True, 'data': [{'name': x['name'], 'role': x['role'], 'repairUnitId': x['supplier_id'] or '', 'enabled': bool(x['enabled'])} for x in rows]})
    return NOT_HANDLED


def post(ctx):
    path = ctx.route()
    if path == '/api/admin/backups':
        user = ctx.require_user({'admin'})
        data = ctx.body()
        app = ctx.services.SimpleNamespace(DB_PATH=ctx.services.DB_PATH, DATABASE_URL=ctx.services.DATABASE_URL, db=ctx.services.db, beijing_now=ctx.services.beijing_now)
        return ctx.send_json({'ok': True, 'data': ctx.services.DATA_BACKUPS.start(app, user, data.get('requestId'), data.get('kind', 'full'))})
    data = ctx.body()
    if path == '/api/admin/update-logs':
        return ctx.send_json({'ok': True, 'data': ctx.services.update_logs.UpdateLogs(ctx.services.db, ctx.services.now, ctx.services.OrderConflict).save(ctx.require_user({'admin'}), data)})
    if path == '/api/update-logs/read':
        return ctx.send_json({'ok': True, 'data': ctx.services.update_logs.UpdateLogs(ctx.services.db, ctx.services.now, ctx.services.OrderConflict).read(ctx.require_user(), data)})
    user = ctx.require_user()
    if path == '/api/admin/orders/export':
        ctx.require_user({'admin'})
        if 'q' in data:
            from urllib.parse import urlencode
            with ctx.services.db() as conn:
                data = {**data, 'ids': ctx.services.admin_loading.repair_ids(conn, urlencode({'q': str(data['q']), 'sortRules': str(data.get('sortRules', ''))}))}
        return ctx.send_json({'ok': True, 'data': ctx.services.repair_export.export(ctx.services.db, user, data, ctx.services.now(), ctx.services.repair_cost, ctx.services.supplier_receipt_time)})
    if path == '/api/admin/offline-orders/delete':
        return ctx.send_json({'ok': True, 'data': ctx.services.offline.admin_delete(user, data)})
    if path == '/api/admin/orders/delete':
        ctx.require_user({'admin'})
        result = ctx.services.order_deletion.delete(ctx.services.SimpleNamespace(DB_PATH=ctx.services.DB_PATH, DATABASE_URL=ctx.services.DATABASE_URL, db=ctx.services.db, master=ctx.services.master, order_version=ctx.services.order_version, OrderConflict=ctx.services.OrderConflict), user, data)
        return ctx.send_json({'ok': True, 'data': result})
    if path == '/api/admin/users/delete-retired':
        ctx.require_user({'admin'})
        return ctx.send_json({'ok': True, 'data': ctx.services.master.delete_retired_user(int(data.get('id', 0)), user)})
    if path == '/api/admin/users':
        ctx.require_user({'admin'})
        return ctx.send_json({'ok': True, 'data': ctx.services.master.save_user(None, data, user)})
    if path.startswith('/api/admin/catalog/'):
        ctx.require_user({'admin'})
        return ctx.send_json({'ok': True, 'data': ctx.services.master.save_catalog(path.rsplit('/', 1)[1], None, data, user)})
    return NOT_HANDLED


def put(ctx):
    path = ctx.route()
    user = ctx.require_user()
    data = ctx.body()
    if path.startswith('/api/admin/') and 'expectedRevision' not in data:
        data['expectedRevision'] = getattr(ctx, 'headers', {}).get('If-Match', '')
    if path.startswith('/api/admin/users/'):
        ctx.require_user({'admin'})
        return ctx.send_json({'ok': True, 'data': ctx.services.master.save_user(int(path.rsplit('/', 1)[1]), data, user)})
    if path.startswith('/api/admin/catalog/'):
        ctx.require_user({'admin'})
        parts = path.split('/')
        return ctx.send_json({'ok': True, 'data': ctx.services.master.save_catalog(parts[-2], parts[-1], data, user)})
    return NOT_HANDLED
