"""Extracted existing rules; the request supplies its service context."""
class AccessMixin:

    def current_user(self):
        token = self.headers.get('Authorization', '').replace('Bearer ', '').strip()
        if not token:
            return None
        # Reuse authentication only within this one short GET. Streams and writes
        # must reauthenticate against the live session on every check.
        short_read=self.command=='GET' and self.route()!='/api/order-events'
        if short_read and hasattr(self,'_request_actor'):return self._request_actor
        with self.services.db() as conn:
            user=conn.execute('SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires_at>? AND u.enabled=1 AND u.approved=1', (token, self.services.datetime.now().isoformat())).fetchone()
        if short_read:self._request_actor=user
        return user

    def require_user(self, roles=None):
        user = self.current_user()
        if not user or user['role'] not in self.services.ACTIVE_ROLES or (roles and user['role'] not in roles):
            raise PermissionError('请先登录/账号无权限')
        # Version-only reads authorize the requested module in refresh_scopes.
        if self.command=='GET' and self.route()=='/api/module-sync':return user
        if user['role'] == 'boss' and (not (self.command == 'GET' and self.route() in ('/api/order-sync', '/api/order-events', '/api/knowledge-library', '/api/me', '/api/update-logs', '/api/boss-orders/repairs', '/api/boss-orders/offline', '/api/boss-orders/returns') or (self.command == 'POST' and self.route() in ('/api/me/password', '/api/update-logs/read')))):
            raise PermissionError('Boss工作台仅支持只读查看订单')
        tax_orders=(self.command=='GET' and (self.route() in ('/api/finance-orders/repair_orders','/api/finance-orders/repair-archive','/api/finance-orders/repair-proofs','/api/finance-orders/offline_orders','/api/finance-orders/offline-archive','/api/order-sync','/api/order-events') or self.services.re.fullmatch('/api/finance-orders/repairs/[^/]+/videos/[a-f0-9]{32}',self.route()))) or (self.command=='POST' and self.route() in ('/api/finance-orders/repair_orders/export','/api/finance-orders/offline_orders/export'))
        if user['role'] == 'tax' and not tax_orders and self.route() not in ('/api/knowledge-library', '/api/knowledge-library/categories', '/api/workspace-notes', '/api/me', '/api/me/password', '/api/me/table-layouts', '/api/job-guides', '/api/job-guides/contacts', '/api/finance-weekly', '/api/update-logs', '/api/update-logs/read'):
            raise PermissionError('财税账号无权访问此业务模块')
        if user['role'] == 'research' and self.route() not in ('/api/knowledge-library', '/api/knowledge-library/categories', '/api/workspace-notes', '/api/me', '/api/me/password', '/api/me/table-layouts', '/api/job-guides', '/api/job-guides/contacts', '/api/work-records', '/api/work-records/options', '/api/research-knowledge', '/api/research-knowledge/categories', '/api/research-projects', '/api/research-projects/owners', '/api/update-logs', '/api/update-logs/read'):
            raise PermissionError('研发账号无权访问此业务模块')
        return user

    def check_service_modules(self, method):
        if self.route().startswith(('/api/orders', '/api/return-', '/api/attachment', '/api/fault-videos', '/api/service-users')):
            actor = self.require_user()
            fresh=actor
            if method!='GET':
                with self.services.db() as conn:
                    fresh=conn.execute('SELECT * FROM users WHERE id=?', (actor['id'],)).fetchone()
            self.services.repair_modules.check(fresh or actor, self.route(), method, self.services.urlparse(self.path).query)
        module = self.services.finance_tasks.route_module(self.route(), method, self.services.urlparse(self.path).query)
        if module:
            actor = self.require_user()
            fresh=actor
            if method!='GET':
                with self.services.db() as conn:
                    fresh=conn.execute('SELECT * FROM users WHERE id=?', (actor['id'],)).fetchone()
            self.services.finance_tasks.require(fresh or actor, module)
        match = self.services.re.fullmatch('/api/orders/([^/]+)(?:/[^/]+)?', self.route())
        if match and match.group(1) != 'by-tracking':
            user = self.require_user()
            with self.services.db() as conn:
                row = conn.execute('SELECT status,merged_into,deleted_at FROM orders WHERE id=?', (self.services.unquote(match.group(1)),)).fetchone()
            if row:
                self.services.repair_drafts.authorize(row, user, method != 'GET')
                if row['status'] == -1 and method == 'POST' and (not self.route().endswith(('/bind-tracking', '/delete'))):
                    raise ValueError('请先补填快递单号，再办理维修/收费')
        modules = self.services.service_modules.route_modules(self.route(), method, self.services.urlparse(self.path).query)
        if modules:
            user = self.require_user()
            fresh=user
            if method!='GET':
                with self.services.db() as conn:
                    fresh=conn.execute('SELECT * FROM users WHERE id=?', (user['id'],)).fetchone()
            self.services.service_modules.require(fresh or user, modules)

    def check_order_version(self, row):
        if dict(row).get('deleted_at'):
            raise self.services.OrderConflict('订单已删除，仅供查看')
        expected = getattr(self, 'headers', {}).get('If-Match', '').strip('"')
        self.services.concurrency.check(row, expected)
