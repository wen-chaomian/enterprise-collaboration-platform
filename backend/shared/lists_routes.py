"""lists HTTP operations; existing access and business rules are preserved."""
from core.routing import NOT_HANDLED


def get(ctx):
    path = ctx.route()
    if path in ('/api/orders', '/api/offline-orders', '/api/payment-requests', '/api/refunds') and 'pageSize' in ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query):
        user = ctx.require_user()
        table = path.rsplit('/', 1)[1].replace('-', '_')
        where = '1=1'
        params = []
        ordering = 'created_at DESC,id DESC'
        if table == 'orders':
            where = "merged_into='' AND deleted_at=''"
            if user['role'] in ('repair', 'supplier'):
                where = "supplier_id=? AND repair_unit_kind!='other' AND status>=0 AND merged_into='' AND deleted_at=''"
                params = [user['supplier_id']]
                if user['role'] == 'supplier':
                    where += " AND updated_at>=datetime('now','-60 days','+8 hours')"
            ordering = 'urgent DESC,CASE WHEN urgent=1 THEN urgent_at ELSE updated_at END DESC,id DESC'
            public = lambda row: ctx.services.order_public(row, user['role'], user['account'])
        elif table == 'offline_orders':
            ctx.services.offline.authorize(user)
            where = 'owner_user_id=?'
            params = [user['id']]
            public = ctx.services.offline.public
        elif table == 'payment_requests':
            where, params = ctx.services.payment_workflow.list_scope(user, ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).get('trash', [''])[0] == '1')
            public = lambda row: ctx.services.payment_workflow.public(ctx.services, row)
        else:
            if user['role'] not in ('service', 'finance', 'cashier', 'admin'):
                raise PermissionError('无权查看款项申请')
            if user['role'] == 'service':
                where = 'created_by=?'
                params = [user['account']]
            public = lambda row: {**dict(row), 'version': ctx.services.concurrency.version(row), 'proofImages': ctx.services.json_load(row['proof_images'], [])}
        with ctx.services.db() as conn:
            result = ctx.read_list(conn, table, where, params, ordering, public, user)
        return ctx.send_json({'ok': True, 'data': result})
    return NOT_HANDLED
