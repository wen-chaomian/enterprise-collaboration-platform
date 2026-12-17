"""FastAPI network entry. Existing business services are invoked without a second HTTP server.

SQLite work runs in a bounded thread pool. Response chunks use a bounded queue;
SSE uses async waits rather than keeping one worker occupied per browser tab.
"""
import asyncio
import concurrent.futures
import json
import logging
import tempfile
import threading
import time
import uuid
from contextlib import asynccontextmanager
from email.message import Message

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool
from core.schemas import body_limit, validate_payload
from core.errors import error_response

log = logging.getLogger('platform.http')


class Disconnected(OSError):
    pass


class Channel:
    def __init__(self, loop):
        self.loop = loop
        self.headers = loop.create_future()
        self.chunks = asyncio.Queue(maxsize=4)
        self.closed = threading.Event()
        self.timeout = 180

    def settimeout(self, value): self.timeout = value

    def write(self, data):
        if self.closed.is_set(): raise Disconnected()
        for offset in range(0, len(data), 256 * 1024):
            future = asyncio.run_coroutine_threadsafe(self.chunks.put(bytes(data[offset:offset+256*1024])), self.loop)
            started = time.monotonic()
            while True:
                try:
                    future.result(timeout=.25)
                    break
                except concurrent.futures.TimeoutError:
                    if self.closed.is_set() or time.monotonic() - started > self.timeout:
                        future.cancel()
                        raise Disconnected()
        return len(data)

    def flush(self):
        if self.closed.is_set(): raise Disconnected()

    def publish(self, status, headers):
        def ready():
            if not self.headers.done(): self.headers.set_result((status, headers))
        self.loop.call_soon_threadsafe(ready)


def request_context(core, request, body, channel):
    from core.request import RequestSupport
    from http.server import SimpleHTTPRequestHandler

    class Context(RequestSupport, SimpleHTTPRequestHandler):
        # No socket/HTTP parser is constructed. Uvicorn owns the connection.
        def __init__(self):
            self.services = core
            self.directory = str(core.FRONTEND_ROOT)
            self.path = request.scope.get('raw_path', request.url.path.encode()).decode('latin1')
            if request.url.query: self.path += '?' + request.url.query
            self.command = request.method
            self.request_version = 'HTTP/1.1'
            self.client_address = (request.client.host, request.client.port) if request.client else ('', 0)
            self.headers = Message()
            for key, value in request.headers.items(): self.headers[key] = value
            self.rfile = body
            self.wfile = channel
            self.connection = channel
            self.close_connection = False
            self.status = 200
            self.response_headers = []
            self.headers_sent = False

        def send_response(self, code, message=None):
            if self.headers_sent: raise Disconnected('response already started')
            self.status = code
            self.response_headers = []

        def send_header(self, key, value):
            self.response_headers.append((key.lower(), str(value)))

        def end_headers(self):
            if self.headers_sent: return
            self.headers_sent = True
            headers = dict(self.response_headers)
            headers.update({'cache-control':'no-store, no-cache, must-revalidate, max-age=0',
                'pragma':'no-cache', 'expires':'0', 'access-control-allow-origin':core.CORS_ORIGIN,
                'access-control-allow-headers':'Content-Type, Authorization, If-Match, Idempotency-Key, X-Platform-View',
                'access-control-allow-methods':'GET, POST, PUT, OPTIONS',
                'x-content-type-options':'nosniff','x-frame-options':'SAMEORIGIN','referrer-policy':'same-origin'})
            # Hop-by-hop headers belong to Uvicorn, not business handlers.
            for key in ('connection', 'transfer-encoding'): headers.pop(key, None)
            channel.publish(self.status, headers)

        def body(self):
            if not hasattr(self, '_json'):
                self._json = validate_payload(self.route(), super().body())
            return self._json

        def log_message(self, *args): pass
    return Context()


async def event_stream(core, ctx):
    roles = {'service','repair','supplier','admin','finance','cashier','purchase','research','boss','tax'}
    try:
        await run_in_threadpool(ctx.check_service_modules, 'GET')
        await run_in_threadpool(ctx.require_user, roles)
    except Exception as exc:
        status, payload = error_response(core, exc)
        return JSONResponse(payload, status_code=status)

    from urllib.parse import parse_qs,urlsplit
    from core import refresh_scopes,change_bus
    scope=parse_qs(urlsplit(ctx.path).query).get('scope',[''])[0]
    try:
        dependencies=refresh_scopes.dependencies(scope) if scope else ('*',)
        if scope:refresh_scopes.authorize(await run_in_threadpool(ctx.require_user,roles),scope)
    except Exception as exc:
        status,payload=error_response(core,exc)
        return JSONResponse(payload,status_code=status)
    bus=change_bus.hub(change_bus.identity(core));bus.start()
    def revision(renew=False):
        from core import read_cache
        user = ctx.require_user(roles)
        known={}
        with core.db() as conn:
            version=refresh_scopes.revision(core,conn,user,scope,known) if scope else core.order_sync_revision(conn,user)
        if renew and scope:read_cache.renew_view(ctx,user,scope,known)
        return version

    async def events():
        last = None
        heartbeat = 0
        lease_checked=0;observed=None
        try:
            while True:
                marker=bus.stamp(dependencies)
                due=30 if bus.healthy else 5
                now=time.monotonic()
                renew=now-lease_checked>=due
                if marker!=observed or renew:
                    if renew:lease_checked=now
                    observed=marker
                    current = await run_in_threadpool(revision,renew)
                    if current != last:
                        yield ('data: '+json.dumps({'revision':current})+'\n\n').encode()
                        last = current
                if time.monotonic() - heartbeat >= 5:
                    yield b': heartbeat\n\n'
                    heartbeat = time.monotonic()
                await asyncio.sleep(.25)
        except PermissionError:
            return
    return StreamingResponse(events(), media_type='text/event-stream',
        headers={'Cache-Control':'no-store','X-Accel-Buffering':'no','Access-Control-Allow-Origin':core.CORS_ORIGIN})


def create_app(core=None, initialize=True, start_workers=True):
    if core is None:
        import app as core

    @asynccontextmanager
    async def lifespan(application):
        if initialize: await run_in_threadpool(core.init_db)
        from modules.contracts.runtime import Runtime
        runtime = await run_in_threadpool(Runtime, core) if initialize and getattr(core,'DATABASE_URL','') else None
        application.state.contract_runtime = runtime
        if runtime and start_workers: await run_in_threadpool(runtime.resume)
        try:
            yield
        finally:
            if application.state.contract_runtime:
                await run_in_threadpool(application.state.contract_runtime.close)

    application = FastAPI(title='企业协同平台 API', version='1.0', lifespan=lifespan,
        docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)
    application.state.core = core
    application.state.active_requests = 0

    @application.middleware('http')
    async def observability(request, call_next):
        ident = uuid.uuid4().hex
        start = time.monotonic()
        response = await call_next(request)
        response.headers['X-Request-ID'] = ident
        elapsed = time.monotonic()-start
        if elapsed > 1 or response.status_code >= 500:
            log.warning('request=%s method=%s path=%s status=%s seconds=%.3f', ident, request.method, request.url.path, response.status_code, elapsed)
        return response

    async def dispatch(request: Request):
        channel = Channel(asyncio.get_running_loop())
        body = tempfile.SpooledTemporaryFile(max_size=1024*1024)
        ctx = request_context(core, request, body, channel)
        if request.method == 'GET' and request.url.path.rstrip('/') == '/api/order-events':
            body.close()
            return await event_stream(core, ctx)
        try:
            if request.method in ('POST','PUT'):
                limit = body_limit(request.url.path.rstrip('/'))
                size = 0
                declared = request.headers.get('content-length')
                if declared is not None and (int(declared) < 0 or int(declared) > limit):
                    raise ValueError('本次上传内容超过总大小限制，请分批保存')
                # Check authentication/module boundary before accepting a large upload.
                await run_in_threadpool(ctx.check_service_modules, request.method)
                if ctx.route() not in ('/api/login','/api/register'):
                    await run_in_threadpool(ctx.require_user)
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > limit: raise ValueError('本次上传内容超过总大小限制，请分批保存')
                    await run_in_threadpool(body.write, chunk)
                if declared is not None and size != int(declared): raise ValueError('上传未完成，请重试')
                body.seek(0)
                if declared is None: ctx.headers['Content-Length'] = str(size)
        except Exception as exc:
            body.close()
            status, payload = error_response(core, exc)
            return JSONResponse(payload, status_code=status)
        except BaseException:
            body.close()
            raise

        def run():
            try:
                if request.method in ('GET', 'POST', 'PUT'):
                    from core.routing import execute
                    execute(ctx, request.method)
                elif request.method in ('HEAD', 'OPTIONS'):
                    getattr(ctx, 'do_' + request.method)()
                else:
                    ctx.send_json({'ok':False,'message':'不支持的请求方式'},405)
            except (OSError, asyncio.CancelledError):
                pass
            except Exception:
                log.exception('unhandled request method=%s path=%s', request.method, request.url.path)
                if not ctx.headers_sent: ctx.send_json({'ok':False,'message':'服务暂时不可用，请稍后重试'},500)
            finally:
                body.close()
                if not ctx.headers_sent:
                    channel.publish(500, {'content-type':'application/json'})
                if not channel.closed.is_set():
                    future = asyncio.run_coroutine_threadsafe(channel.chunks.put(None), channel.loop)
                    while not channel.closed.is_set():
                        try:
                            future.result(timeout=.25)
                            break
                        except concurrent.futures.TimeoutError: pass
                    if not future.done(): future.cancel()

        task = asyncio.create_task(run_in_threadpool(run))
        application.state.active_requests += 1
        def done(_): application.state.active_requests -= 1
        task.add_done_callback(done)
        try:
            status, headers = await channel.headers
        except BaseException:
            channel.closed.set()
            raise
        async def chunks():
            try:
                while True:
                    chunk = await channel.chunks.get()
                    if chunk is None: break
                    if request.method != 'HEAD': yield chunk
            finally:
                channel.closed.set()
        return StreamingResponse(chunks(), status_code=status, headers=headers)

    # Specific contract/admin AI endpoints precede generic admin dispatch.
    from modules.contracts.api import install as install_contracts
    install_contracts(application, core)

    from core.router import register_routes
    register_routes(application, dispatch)

    @application.get('/api/openapi.json', include_in_schema=False)
    async def schema(request: Request):
        with tempfile.TemporaryFile() as body:
            ctx = request_context(core, request, body, Channel(asyncio.get_running_loop()))
            try: await run_in_threadpool(ctx.require_user, {'admin'})
            except PermissionError as exc: return JSONResponse({'ok':False,'message':str(exc)},status_code=401)
        return JSONResponse(application.openapi())

    application.add_api_route('/{path:path}', dispatch, methods=['GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS'], include_in_schema=False)
    return application

app = create_app()
