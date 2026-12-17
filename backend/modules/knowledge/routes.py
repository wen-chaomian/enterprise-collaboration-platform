"""knowledge HTTP operations; existing access and business rules are preserved."""
from core.routing import NOT_HANDLED


def get(ctx):
    path = ctx.route()
    if path in ('/api/knowledge-library', '/api/knowledge-library/categories'):
        return ctx.send_json({'ok': True, 'data': ctx.services.knowledge_library.handle(ctx.services, ctx.require_user(), 'GET', path, {})})
    if path in ('/api/service-knowledge', '/api/service-knowledge/categories'):
        return ctx.send_json({'ok': True, 'data': ctx.services.knowledge_library.legacy(ctx.services, ctx.require_user(), 'GET', path, {}, 'service')})
    if path in ('/api/research-knowledge', '/api/research-knowledge/categories'):
        return ctx.send_json({'ok': True, 'data': ctx.services.knowledge_library.legacy(ctx.services, ctx.require_user(), 'GET', path, {}, 'research')})
    return NOT_HANDLED


def post(ctx):
    path = ctx.route()
    if path in ('/api/knowledge-library', '/api/knowledge-library/categories'):
        return ctx.send_json({'ok': True, 'data': ctx.services.knowledge_library.handle(ctx.services, ctx.require_user(), 'POST', path, ctx.body())})
    if path in ('/api/service-knowledge', '/api/service-knowledge/categories'):
        return ctx.send_json({'ok': True, 'data': ctx.services.knowledge_library.legacy(ctx.services, ctx.require_user(), 'POST', path, ctx.body(), 'service')})
    if path in ('/api/research-knowledge', '/api/research-knowledge/categories'):
        return ctx.send_json({'ok': True, 'data': ctx.services.knowledge_library.legacy(ctx.services, ctx.require_user(), 'POST', path, ctx.body(), 'research')})
    data = ctx.body()
    user = ctx.require_user()
    return NOT_HANDLED
