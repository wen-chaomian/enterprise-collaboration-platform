"""returns HTTP operations; existing access and business rules are preserved."""
from core.routing import NOT_HANDLED


def get(ctx):
    path = ctx.route()
    return_video = ctx.services.re.fullmatch('/api/return-orders/([^/]+)/videos/([a-f0-9]{32})', path)
    if return_video:
        return ctx.services.order_videos.serve(ctx, ctx.services.SimpleNamespace(DB_PATH=ctx.services.DB_PATH, db=ctx.services.db, returns=ctx.services.returns), *return_video.groups(), returns=True)
    if path == '/api/return-tracking-check':
        ctx.require_user({'service'})
        query = ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query)
        tracking = query.get('tracking_no', [''])[0].strip()
        exclude = query.get('exclude_id', [''])[0]
        if not tracking or len(tracking) > 100:
            raise ValueError('请填写有效退货快递单号')
        with ctx.services.db() as conn:
            row = conn.execute('SELECT id,deleted_at FROM return_orders WHERE TRACKING_KEY(tracking_no)=TRACKING_KEY(?) AND id!=?', (tracking, exclude)).fetchone()
        return ctx.send_json({'ok': True, 'data': {'exists': bool(row), 'deleted': bool(row and row['deleted_at'])}})
    if path == '/api/return-config':
        return ctx.send_json({'ok': True, 'data': ctx.services.returns.config(ctx.require_user())})
    if path == '/api/admin/return-orders':
        return ctx.send_json({'ok': True, 'data': ctx.services.returns.list(ctx.require_user({'admin'}), ctx.services.urlparse(ctx.path).query, admin=True)})
    if path == '/api/return-orders':
        return ctx.send_json({'ok': True, 'data': ctx.services.returns.list(ctx.require_user(), ctx.services.urlparse(ctx.path).query)})
    return_detail = ctx.services.re.fullmatch('/api/return-orders/([^/]+)', path)
    if return_detail:
        item = ctx.services.returns.get(ctx.require_user(), ctx.services.unquote(return_detail.group(1)))
        return ctx.send_json({'ok': True, 'data': ctx.services.lazy_attachments.compact(item, 'return_orders', item['id'])})
    return NOT_HANDLED


def post(ctx):
    path = ctx.route()
    if path == '/api/return-videos':
        raise ValueError('退货订单已取消图片和视频上传')
    deduction_video = ctx.services.re.fullmatch('/api/return-orders/([^/]+)/deduction-videos', path)
    if deduction_video:
        return ctx.services.order_videos.upload(ctx, ctx.services.SimpleNamespace(DB_PATH=ctx.services.DB_PATH, db=ctx.services.db, returns=ctx.services.returns), deduction_video.group(1), kind='return_deduction')
    data = ctx.body()
    user = ctx.require_user()
    return_delete = ctx.services.re.fullmatch('/api/return-orders/([^/]+)/delete', path)
    if return_delete:
        result = ctx.services.order_deletion.delete_return(ctx.services.SimpleNamespace(DB_PATH=ctx.services.DB_PATH, db=ctx.services.db, master=ctx.services.master, OrderConflict=ctx.services.OrderConflict), user, ctx.services.unquote(return_delete.group(1)), data, getattr(ctx, 'headers', {}).get('If-Match', '').strip('"'))
        return ctx.send_json({'ok': True, 'data': result})
    if path == '/api/return-orders':
        return ctx.send_json({'ok': True, 'data': ctx.services.returns.save(user, data, key=getattr(ctx, 'headers', {}).get('Idempotency-Key', ''))})
    return_action = ctx.services.re.fullmatch('/api/return-orders/([^/]+)/actions', path)
    if return_action:
        return ctx.send_json({'ok': True, 'data': ctx.services.returns.action(user, ctx.services.unquote(return_action.group(1)), data, getattr(ctx, 'headers', {}).get('If-Match', '').strip('"'), getattr(ctx, 'headers', {}).get('Idempotency-Key', ''))})
    return NOT_HANDLED


def put(ctx):
    path = ctx.route()
    user = ctx.require_user()
    data = ctx.body()
    if path.startswith('/api/admin/') and 'expectedRevision' not in data:
        data['expectedRevision'] = getattr(ctx, 'headers', {}).get('If-Match', '')
    return_edit = ctx.services.re.fullmatch('/api/return-orders/([^/]+)', path)
    if return_edit:
        return ctx.send_json({'ok': True, 'data': ctx.services.returns.save(user, data, ctx.services.unquote(return_edit.group(1)), getattr(ctx, 'headers', {}).get('If-Match', '').strip('"'))})
    return NOT_HANDLED
