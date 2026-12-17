"""offline HTTP operations; existing access and business rules are preserved."""
from core.routing import NOT_HANDLED


def get(ctx):
    path = ctx.route()
    if path == '/api/offline-orders-export':
        user = ctx.require_user({'service', 'admin'})
        return ctx.send_json({'ok': True, 'data': ctx.services.offline_export.export(ctx.services.offline, user)})
    if path in ('/api/offline-customers', '/api/offline-orders'):
        user = ctx.require_user({'service', 'admin'})
        return ctx.send_json({'ok': True, 'data': ctx.list_payload(ctx.services.offline.list(user, customers=path.endswith('customers')), 'offline_orders') if path.endswith('orders') else ctx.services.offline.list(user, customers=True)})
    if path.startswith('/api/offline-customers/') or path.startswith('/api/offline-orders/'):
        user = ctx.require_user({'service', 'admin'})
        item = ctx.services.offline.get(user, ctx.services.unquote(path.rsplit('/', 1)[1]), customers=path.startswith('/api/offline-customers/'))
        if item and path.startswith('/api/offline-orders/'):
            item = ctx.services.lazy_attachments.compact(item, 'offline_orders', item['id'])
        return ctx.send_json({'ok': True, 'data': item})
    if path == '/api/offline-master-data':
        user = ctx.require_user({'service', 'admin'})
        catalog = ctx.services.master.snapshot(user)
        return ctx.send_json({'ok': True, 'data': {'companies': catalog['companies'], 'companyFilters': catalog['companyFilters'], 'collectionMethods': ['微信／支付宝支付', '对公支付'], 'customerChannels': list(dict.fromkeys(['微信'] + [x['name'] for x in catalog['sources'] if x['name'] not in ('线下', '店铺')])), 'brands': catalog['brands']}})
    return NOT_HANDLED


def post(ctx):
    path = ctx.route()
    data = ctx.body()
    user = ctx.require_user()
    if path == '/api/offline-orders-export':
        ids = data.get('ids')
        if ids is None:
            raise ValueError('请提供筛选后的订单列表')
        return ctx.send_json({'ok': True, 'data': ctx.services.offline_export.export(ctx.services.offline, user, ids)})
    if path == '/api/offline-customers':
        ctx.services.offline.authorize(user)
        raise ValueError('请通过新建线下订单自动建立客户档案')
    offline_note = ctx.services.re.fullmatch('/api/offline-orders/([^/]+)/notes', path)
    if offline_note:
        return ctx.send_json({'ok': True, 'data': ctx.services.offline.save_note(ctx.require_user({'service'}), ctx.services.unquote(offline_note.group(1)), data)})
    if path == '/api/offline-orders':
        return ctx.send_json({'ok': True, 'data': ctx.services.offline.save(user, data, request_key=getattr(ctx, 'headers', {}).get('Idempotency-Key', ''))})
    offline_refund = ctx.services.re.fullmatch('/api/offline-orders/([^/]+)/refund', path)
    if offline_refund:
        expected = getattr(ctx, 'headers', {}).get('If-Match', '').strip('"')
        return ctx.send_json({'ok': True, 'data': ctx.services.offline.refund(user, ctx.services.unquote(offline_refund.group(1)), data, expected)})
    return NOT_HANDLED


def put(ctx):
    path = ctx.route()
    user = ctx.require_user()
    data = ctx.body()
    if path.startswith('/api/admin/') and 'expectedRevision' not in data:
        data['expectedRevision'] = getattr(ctx, 'headers', {}).get('If-Match', '')
    if path.startswith('/api/offline-customers/'):
        with ctx.services.db() as conn:
            ctx.services.offline.owned(conn, 'offline_customers', ctx.services.unquote(path.rsplit('/', 1)[1]), user)
        raise ValueError('请在对应线下订单中修改客户资料')
    if path.startswith('/api/offline-orders/'):
        expected = getattr(ctx, 'headers', {}).get('If-Match', '').strip('"')
        return ctx.send_json({'ok': True, 'data': ctx.services.offline.save(user, data, ctx.services.unquote(path.rsplit('/', 1)[1]), expected)})
    return NOT_HANDLED
