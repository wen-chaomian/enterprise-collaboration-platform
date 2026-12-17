"""attachments HTTP operations; existing access and business rules are preserved."""
from core.routing import NOT_HANDLED


def get(ctx):
    path = ctx.route()
    if path == '/api/attachment':
        user = ctx.require_user()
        content = ctx.services.lazy_attachments.resolve(ctx.path, ctx.attachment_lookup(user))
        if ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).get('preview') == ['1']:
            content = ctx.services.attachment_previews.thumbnail(content)
        return ctx.send_json({'ok': True, 'data': content})
    return NOT_HANDLED


def post(ctx):
    path = ctx.route()
    if path == '/api/fault-videos':
        return ctx.services.order_videos.upload(ctx, ctx.services.SimpleNamespace(DB_PATH=ctx.services.DB_PATH, db=ctx.services.db))
    data = ctx.body()
    user = ctx.require_user()
    return NOT_HANDLED
