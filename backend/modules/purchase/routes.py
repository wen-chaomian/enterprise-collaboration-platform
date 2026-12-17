"""purchase HTTP operations; existing access and business rules are preserved."""
from core.routing import NOT_HANDLED


def get(ctx):
    path = ctx.route()
    if path == '/api/purchase-weekly':
        return ctx.send_json({'ok': True, 'data': ctx.services.purchase_weekly.handle(ctx.services, ctx.require_user(), 'GET', {k: v[0] for k, v in ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).items()})})
    if path in ('/api/purchase-records', '/api/purchase-records/suppliers'):
        return ctx.send_json({'ok': True, 'data': ctx.services.purchase_records.handle(ctx.services, ctx.require_user(), 'GET', path, {k: v[0] for k, v in ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).items()})})
    return NOT_HANDLED


def post(ctx):
    path = ctx.route()
    if path == '/api/purchase-weekly':
        return ctx.send_json({'ok': True, 'data': ctx.services.purchase_weekly.handle(ctx.services, ctx.require_user(), 'POST', ctx.body())})
    if path in ('/api/purchase-records', '/api/purchase-records/suppliers'):
        return ctx.send_json({'ok': True, 'data': ctx.services.purchase_records.handle(ctx.services, ctx.require_user(), 'POST', path, ctx.body())})
    data = ctx.body()
    user = ctx.require_user()
    return NOT_HANDLED
