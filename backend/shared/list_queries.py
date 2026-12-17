"""Compatibility support for existing business services."""
class ListQueries:
    def list_payload(self, items, kind):
        query = self.services.parse_qs(self.services.urlparse(self.path).query)
        if query.get('compact') == ['1']:
            return [self.services.lazy_attachments.compact(item, kind, item['id']) for item in items]
        return items

    def read_list(self, conn, table, where, params, ordering, public, user):
        query = self.services.parse_qs(self.services.urlparse(self.path).query)
        size = int(query.get('pageSize', ['100'])[0])
        offset = int(query.get('offset', ['0'])[0])
        if not 1 <= size <= 200 or offset < 0:
            raise ValueError('分页参数无效')
        clauses = [where]
        args = list(params)
        search = query.get('q', [''])[0].strip()
        columns = {'orders': ['tracking_no', 'customer', 'product', 'address'], 'offline_orders': ['local_order_no', 'company_name', 'contact_name', 'contact_phone', 'erp_order_no'], 'payment_requests': ['request_no', 'payee_name', 'purpose'], 'refunds': ['tracking_no', 'reason', 'payee_info']}[table]
        if search:
            clauses.append('(' + ' OR '.join((f'{column} LIKE ?' for column in columns)) + ')')
            args.extend(['%' + search + '%'] * len(columns))
        status = query.get('status', [''])[0]
        if status:
            clauses.append(('invoice_status' if table == 'offline_orders' else 'status') + '=?')
            args.append(status)
        if not conn.in_transaction:
            conn.execute('BEGIN')
        revision = self.services.hashlib.sha256(self.services.json.dumps([user['id'], user['role'], user['supplier_id'], self.services.concurrency.counter(conn, 'table:' + table), self.services.concurrency.message_read_revision(conn,user) if table == 'orders' else 0, self.services.master.revision(conn)]).encode()).hexdigest()
        if query.get('snapshot') and query['snapshot'][0] != revision:
            raise self.services.OrderConflict('列表在读取时有更新，请重新读取；未修改任何数据')
        rows = conn.execute(f'SELECT * FROM {table} WHERE ' + ' AND '.join(clauses) + f' ORDER BY {ordering} LIMIT ? OFFSET ?', (*args, size + 1, offset)).fetchall()
        if table == 'orders':
            reads = self.services.order_messages.reads(conn, user['account'])
            public = lambda row: self.services.order_public(row, user['role'], user['account'], reads)
        items = self.list_payload([public(row) for row in rows[:size]], table)
        return {'_page': True, 'items': items, 'snapshot': revision, 'nextOffset': offset + size if len(rows) > size else None}
