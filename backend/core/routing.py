"""Direct domain dispatch shared by ASGI and legacy test adapters."""
from importlib import import_module
from core.route_catalog import PREFIXES

NOT_HANDLED = object()


def domain_for(path):
    candidates = ((prefix, domain) for domain, prefixes in PREFIXES.items() for prefix in prefixes
                  if path == '/api/' + prefix or path.startswith('/api/' + prefix + '/'))
    return max(candidates, key=lambda item: len(item[0]), default=('', 'repair'))[1]


def execute(ctx, method):
    from core.errors import send_error
    from shared import lists_routes
    try:
        ctx.command = method
        if hasattr(ctx,'_request_actor'):del ctx._request_actor
        ctx.check_service_modules(method)
        def dispatch():
            if method == 'GET':
                result = lists_routes.get(ctx)
                if result is not NOT_HANDLED:
                    return result
            domain = domain_for(ctx.route())
            module = import_module('shared.attachments_routes' if domain == 'attachments' else 'modules.' + domain + '.routes')
            operation = getattr(module, method.lower(), None)
            result = operation(ctx) if operation else NOT_HANDLED
            if result is not NOT_HANDLED:
                return result
            if method == 'GET':
                from http.server import SimpleHTTPRequestHandler
                return SimpleHTTPRequestHandler.do_GET(ctx)
            raise ValueError('接口不存在')
        from core import read_cache
        if method == 'GET': return read_cache.read(ctx, dispatch)
        if method == 'POST': return read_cache.write(ctx, dispatch)
        return dispatch()
    except (BrokenPipeError, ConnectionResetError):
        if method != 'GET': raise
    except Exception as exc:
        return send_error(ctx, exc)
