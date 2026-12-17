"""research HTTP operations; existing access and business rules are preserved."""
from core.routing import NOT_HANDLED


def get(ctx):
    path = ctx.route()
    if path in ('/api/research-projects', '/api/research-projects/owners'):
        return ctx.send_json({'ok': True, 'data': ctx.services.research_projects.handle(ctx.services, ctx.require_user(), 'GET', path, {})})
    return NOT_HANDLED


def post(ctx):
    path = ctx.route()
    if path in ('/api/research-projects', '/api/research-projects/owners'):
        return ctx.send_json({'ok': True, 'data': ctx.services.research_projects.handle(ctx.services, ctx.require_user(), 'POST', path, ctx.body())})
    data = ctx.body()
    user = ctx.require_user()
    return NOT_HANDLED
