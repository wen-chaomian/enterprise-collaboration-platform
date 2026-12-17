"""Compatibility support for existing business services."""
class AttachmentAccess:
    def attachment_lookup(self, user):
        cache = {}

        def lookup(kind, ident):
            self.services.service_modules.require(user, self.services.service_modules.for_resource(kind))
            self.services.repair_modules.require(user, {'orders': 'repair', 'return_orders': 'returns'}.get(kind, 'repair'))
            if (kind, ident) in cache:
                return cache[kind, ident]
            with self.services.db() as conn:
                row = self.services.lazy_attachments.preview_row(conn, kind, ident, self.path)
                if row is None:
                    row = conn.execute(f'SELECT * FROM {kind} WHERE id=?', (ident,)).fetchone()
                if not row:
                    raise ValueError('记录/附件已删除')
                if kind == 'orders':
                    if user['role'] in ('repair', 'supplier') and (row['supplier_id'] != user['supplier_id'] or self.services.order_kind(row) == 'other'):
                        raise PermissionError('无权查看附件')
                    result = self.services.order_public(row, user['role'], user['account'])
                elif kind == 'return_orders':
                    self.services.return_orders.authorize(user, row)
                    result = self.services.return_orders.public(row, user)
                elif kind == 'offline_orders':
                    if user['role'] != 'admin' and (user['role'] != 'service' or row['owner_user_id'] != user['id']):
                        raise PermissionError('无权查看附件')
                    result = self.services.offline.public(row)
                elif kind == 'payment_requests':
                    self.services.payment_workflow.visible(user, row)
                    result = self.services.payment_public(row)
                else:
                    if user['role'] not in ('admin', 'finance', 'cashier', 'service') or (user['role'] == 'service' and row['created_by'] != user['account']):
                        raise PermissionError('无权查看附件')
                    result = {**dict(row), 'proofImages': self.services.json_load(row['proof_images'], [])}
            cache[kind, ident] = result
            return result
        return lookup
