"""Compatibility for old fixtures; production is served by Uvicorn/ASGI."""
from http.server import SimpleHTTPRequestHandler
from core.request import RequestSupport
from legacy.login import LegacyLogin
from core.routing import execute

def make_handler(services):
    class Handler(RequestSupport, LegacyLogin, SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            kwargs.setdefault('directory', str(services.FRONTEND_ROOT))
            super().__init__(*args, **kwargs)
        def setup(self):
            super().setup()
            self.connection.settimeout(30)
        def do_GET(self): return execute(self, 'GET')
        def do_POST(self): return execute(self, 'POST')
        def do_PUT(self): return execute(self, 'PUT')
    Handler.services = services
    return Handler
