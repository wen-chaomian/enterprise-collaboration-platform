"""Extracted existing rules; the request supplies its service context."""
class HttpCompatMixin:

    def list_directory(self, path):
        self.send_error(404)
        return None

    def send_head(self):
        parsed = self.services.urlparse(self.path)
        path = '/' + self.services.posixpath.normpath('/' + self.services.unquote(parsed.path).lstrip('/')).lstrip('/')
        if '\\' in path or '\x00' in path:
            self.send_error(404)
            return None

        if path == '/web-apps.js':
            body = ('window.PlatformWebApps=' + self.services.json.dumps(sorted(self.services.WEB_APPS-{'contract'})) + ';\n').encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/javascript; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            return self.services.io.BytesIO(body)
        namespace = path.strip('/').split('/', 1)[0]
        entry = parsed.path == '/work'
        app_name = namespace if namespace in self.services.WEB_APP_NAMES else None
        if entry:
            path = '/platform-login.html'
        else:
            if (namespace in ('workspace-ui', 'mobile', 'supplier', 'm', 'customer-service-web', 'payment', 'payments', 'contract')
                    or not self.services.posixpath.splitext(path)[1] or path.lower().endswith(('.html', '.htm'))
                    or (app_name and app_name not in self.services.WEB_APPS)):
                self.send_error(404)
                return None
            if path.startswith('/service/'):
                path = '/customer-service-web/' + path[len('/service/'):]
            elif path.startswith('/repair/'):
                path = '/mobile/' + path[len('/repair/'):]
            if self.services.WEB_APPS != self.services.WEB_APP_NAMES and not app_name and path.lstrip('/') not in self.services.SHARED_WEB_ASSETS:
                self.send_error(404)
                return None
        self.path = self.services.quote(path, safe='/')
        target = self.services.Path(self.translate_path(self.path)).resolve()
        if self.services.FRONTEND_ROOT.resolve() not in target.parents:
            self.send_error(404)
            return None
        expected_root = {'service': 'customer-service-web', 'repair': 'mobile'}.get(app_name, app_name)
        if self.services.WEB_APPS != self.services.WEB_APP_NAMES and app_name and (target.relative_to(self.services.FRONTEND_ROOT.resolve()).parts[0] != expected_root):
            self.send_error(404)
            return None
        if not target.is_file() or (not entry and target.suffix.lower() in ('.html', '.htm')):
            self.send_error(404)
            return None
        return super().send_head()

    def log_message(self, fmt, *args):
        print('[web]', fmt % args)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        self.send_header('Pragma', 'no-cache')
        self.send_header('Expires', '0')
        self.send_header('Access-Control-Allow-Origin', self.services.CORS_ORIGIN)
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, If-Match, Idempotency-Key, X-Platform-View')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, OPTIONS')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'SAMEORIGIN')
        self.send_header('Referrer-Policy', 'same-origin')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def send_json(self, data, status=200):
        body = self.services.json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        try:
            length = int(self.headers.get('Content-Length', '0'))
            route = self.services.urlparse(self.path).path
            limit = 96 if route == '/api/workspace-notes' else 32
            if self.services.re.fullmatch('/api/(?:orders|return-orders|refunds|payment-requests)(?:/[^/]+(?:/[^/]+)?)?', route):
                limit = 330
            if self.services.re.fullmatch('/api/offline-orders(?:/[^/]+)?', route):
                limit = 970
            if self.services.re.fullmatch('/api/orders/[^/]+/billing', self.services.urlparse(self.path).path):
                limit = 650
            if length < 0 or length > limit * 1024 * 1024:
                raise ValueError('本次上传内容超过总大小限制，请分批保存')
            raw = self.rfile.read(length) or b'{}'
            value = self.services.json.loads(raw)
            if b'/api/attachment?' in raw:
                value = self.services.lazy_attachments.expand(value, self.attachment_lookup(self.require_user()))
            return value
        except (self.services.json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError('请求数据格式错误')

    def route(self):
        return self.services.urlparse(self.path).path.rstrip('/') or '/'

    def stream_orders(self):
        from core.refresh_scopes import revision as scoped_revision,authorize
        from urllib.parse import parse_qs,urlsplit
        refresh_scope=parse_qs(urlsplit(self.path).query).get('scope',[''])[0]
        if refresh_scope:authorize(self.require_user(),refresh_scope)
        self.require_user({'service', 'repair', 'supplier', 'admin', 'finance', 'cashier', 'purchase', 'research', 'boss', 'tax'})
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
        self.send_header('X-Accel-Buffering', 'no')
        self.end_headers()
        self.close_connection = True
        self.connection.settimeout(15)
        observer = self.services.db()
        last_data_version = None
        last_revision = None
        last_scope = None
        last_heartbeat = 0
        try:
            while True:
                user = self.require_user({'service', 'repair', 'supplier', 'admin', 'finance', 'cashier', 'purchase', 'research', 'boss', 'tax'})
                scope = (user['role'], user['supplier_id'])
                version = self.services.time.monotonic() if getattr(observer,'dialect','sqlite')=='postgresql' else observer.execute('PRAGMA data_version').fetchone()[0]
                heartbeat = self.services.time.monotonic() - last_heartbeat >= 5
                if version != last_data_version or scope != last_scope or heartbeat:
                    revision = scoped_revision(self.services,observer,user,refresh_scope) if refresh_scope else self.services.order_sync_revision(observer, user)
                    if revision != last_revision:
                        self.wfile.write(('data: ' + self.services.json.dumps({'revision': revision}) + '\n\n').encode())
                        self.wfile.flush()
                        last_revision = revision
                    last_data_version, last_scope = (version, scope)
                if heartbeat:
                    self.wfile.write(b': heartbeat\n\n')
                    self.wfile.flush()
                    last_heartbeat = self.services.time.monotonic()
                with self.services.ORDER_EVENTS:
                    self.services.ORDER_EVENTS.wait(timeout=1)
        except (OSError, PermissionError):
            pass
        finally:
            observer.close()

    def order_text_label(self, method):
        user = self.require_user({'service'})
        payload = self.body() if method == 'POST' else {k: v[0] for k, v in self.services.parse_qs(self.services.urlparse(self.path).query).items()}
        kind = payload.get('kind')
        ident = payload.get('id')
        if kind not in ('repair', 'offline') or not isinstance(ident, str) or (not ident):
            raise ValueError('订单参数不正确')
        with self.services.db() as conn:
            if method == 'POST':
                conn.execute('BEGIN IMMEDIATE')
            fresh = conn.execute('SELECT * FROM users WHERE id=?', (user['id'],)).fetchone()
            self.services.service_modules.require(fresh or user, (kind,))
            if kind == 'offline':
                self.services.offline.owned(conn, 'offline_orders', ident, user)
            else:
                order = conn.execute('SELECT * FROM orders WHERE id=?', (ident,)).fetchone()
                if not order or order['deleted_at'] or order['merged_into']:
                    raise PermissionError('订单不存在或不可操作')
            row = conn.execute('SELECT text,revision FROM order_text_labels WHERE kind=? AND order_id=?', (kind, ident)).fetchone()
            result = dict(row) if row else {'text': '', 'revision': 0}
            if method == 'POST':
                value = payload.get('text')
                if not isinstance(value, str) or len(value) > 200 or '\n' in value or ('\r' in value):
                    raise ValueError('标签请填写200字以内的单行文字')
                if payload.get('revision') != result['revision']:
                    raise self.services.OrderConflict('标签已被修改，请重新打开后编辑')
                result = {'text': value.strip(), 'revision': result['revision'] + 1}
                conn.execute('INSERT INTO order_text_labels(kind,order_id,text,revision) VALUES(?,?,?,?) ON CONFLICT(kind,order_id) DO UPDATE SET text=excluded.text,revision=excluded.revision', (kind, ident, result['text'], result['revision']))
        return self.send_json({'ok': True, 'data': result})
