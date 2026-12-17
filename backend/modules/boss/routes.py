"""boss HTTP operations; existing access and business rules are preserved."""
from core.routing import NOT_HANDLED


def get(ctx):
    path = ctx.route()
    if path.startswith('/api/boss-orders/'):
        return ctx.send_json({'ok': True, 'data': ctx.services.boss_workspace.read(ctx.services, ctx.require_user({'boss'}), path.rsplit('/', 1)[-1])})
    return NOT_HANDLED
