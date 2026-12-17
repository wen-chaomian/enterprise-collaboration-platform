"""accounts HTTP operations; existing access and business rules are preserved."""
from core.routing import NOT_HANDLED


def get(ctx):
    path = ctx.route()
    if path == '/api/me/return-columns':
        user = ctx.require_user({'repair', 'supplier'})
        with ctx.services.db() as conn:
            result = ctx.services.table_layouts.return_columns(conn, user)
        return ctx.send_json({'ok': True, 'data': result})
    if path == '/api/me/repair-time-columns':
        user = ctx.require_user({'repair', 'supplier'})
        with ctx.services.db() as conn:
            result = ctx.services.table_layouts.repair_times(conn, user)
        return ctx.send_json({'ok': True, 'data': result})
    if path == '/api/me/table-layouts':
        user = ctx.require_user()
        area = ctx.services.parse_qs(ctx.services.urlparse(ctx.path).query).get('platform', [''])[0]
        with ctx.services.db() as conn:
            result = ctx.services.table_layouts.read(conn, user, area)
        return ctx.send_json({'ok': True, 'data': result})
    if path == '/api/me':
        return ctx.send_json({'ok': True, 'data': ctx.services.user_public(ctx.require_user())})
    return NOT_HANDLED


def post(ctx):
    path = ctx.route()
    if path == '/api/me/return-columns':
        user = ctx.require_user({'repair', 'supplier'})
        data = ctx.body()
        with ctx.services.db() as conn:
            result = ctx.services.table_layouts.return_columns(conn, user, data)
        return ctx.send_json({'ok': True, 'data': result})
    if path == '/api/me/repair-time-columns':
        user = ctx.require_user({'repair', 'supplier'})
        data = ctx.body()
        with ctx.services.db() as conn:
            result = ctx.services.table_layouts.repair_times(conn, user, data)
        return ctx.send_json({'ok': True, 'data': result})
    if path == '/api/me/table-layouts':
        user = ctx.require_user()
        data = ctx.body()
        with ctx.services.db() as conn:
            result = ctx.services.table_layouts.save(conn, user, data)
        return ctx.send_json({'ok': True, 'data': result})
    data = ctx.body()
    if path == '/api/login':
        from .device_login import authenticate
        result = authenticate(ctx, data)
        return ctx.send_json(result, 200 if result['ok'] else 401)
    if path == '/api/register':
        raise PermissionError('不开放自主注册，请联系管理员在管理后台创建账号')
    user = ctx.require_user()
    if path == '/api/me/password':
        if user['role'] not in ('service', 'repair', 'supplier', 'finance', 'cashier', 'purchase', 'research', 'boss', 'tax'):
            raise PermissionError('当前角色不支持自助修改密码')
        old = data.get('oldPassword')
        new = data.get('newPassword')
        confirm = data.get('confirmPassword')
        if not all((isinstance(x, str) for x in (old, new, confirm))):
            raise ValueError('请填写原密码、新密码及确认密码')
        if not 6 <= len(new) <= 128:
            raise ValueError('新密码需为6至128位')
        if new != confirm:
            raise ValueError('两次输入的新密码不一致')
        if new == old:
            raise ValueError('新密码不能与原密码相同')
        with ctx.services.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            ctx.services.concurrency.actor(conn, user)
            fresh = conn.execute('SELECT * FROM users WHERE id=?', (user['id'],)).fetchone()
            if not ctx.services.hmac.compare_digest(ctx.services.password_hash(old, fresh['salt']), fresh['password_hash']):
                raise ValueError('原密码不正确')
            salt = ctx.services.secrets.token_hex(16)
            conn.execute('UPDATE users SET password_hash=?,salt=? WHERE id=?', (ctx.services.password_hash(new, salt), salt, user['id']))
            conn.execute('DELETE FROM sessions WHERE user_id=?', (user['id'],))
            ctx.services.master.audit(conn, 'users', user['id'], user, {}, {'name': user['name'], 'account': user['account'], 'password_changed': True})
        return ctx.send_json({'ok': True, 'data': {'changed': True}})
    return NOT_HANDLED
