"""Issue short-lived workspace sessions and independently revocable remembered logins."""
import hashlib
import secrets
from datetime import datetime, timedelta

TABLE_SQL = """CREATE TABLE IF NOT EXISTS remembered_logins(
 token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 password_version TEXT NOT NULL, expires_at TEXT NOT NULL)"""


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def authenticate(ctx, data):
    services = ctx.services
    action = data.get('action', 'password')
    account = str(data.get('account', '')).strip()
    with services.db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        if action == 'forget':
            conn.execute('DELETE FROM remembered_logins WHERE token_hash=?', (digest(str(data.get('credential', ''))),))
            return {'ok': True}
        if action == 'logout':
            token = ctx.headers.get('Authorization', '').removeprefix('Bearer ').strip()
            conn.execute('DELETE FROM sessions WHERE token=?', (token,))
            return {'ok': True}
        if action == 'remembered':
            user = conn.execute("""SELECT u.* FROM remembered_logins r JOIN users u ON u.id=r.user_id
                WHERE r.token_hash=? AND r.password_version=u.salt AND r.expires_at>?
                AND ACCOUNT_KEY(u.account)=ACCOUNT_KEY(?)""",
                (digest(str(data.get('credential', ''))), datetime.now().isoformat(), account)).fetchone()
            if not user:
                return {'ok': False, 'code': 'REMEMBERED_EXPIRED', 'message': '登录已失效，请重新输入密码'}
        elif action == 'password':
            matches = conn.execute('SELECT * FROM users WHERE ACCOUNT_KEY(account)=ACCOUNT_KEY(?)', (account,)).fetchall()
            if len(matches)>1:
                raise ValueError('账号存在大小写重名，请联系管理员修改账号后登录')
            user = matches[0] if matches else None
            if not user or not services.hmac.compare_digest(services.password_hash(str(data.get('password','')),user['salt']),user['password_hash']):
                raise ValueError('账号/密码不正确')
        else:
            raise ValueError('登录操作无效')
        if user['role'] not in services.ACTIVE_ROLES or not user['approved'] or not user['enabled']:
            raise PermissionError('账号未审核、已停用或角色不可用')
        if data.get('workspace') == 'contract' and user['role'] != 'service':
            raise PermissionError('合同工作台仅限客服账号登录')
        area = 'repair' if user['role']=='supplier' else user['role']
        if data.get('webLogin') is True and area not in services.WEB_APPS:
            raise PermissionError('此工作台暂未开放')
        result = services.user_public(user)
        result['token'] = secrets.token_urlsafe(32)
        conn.execute('INSERT INTO sessions(token,user_id,expires_at) VALUES(?,?,?)',
                     (result['token'], user['id'], (datetime.now()+timedelta(days=7)).isoformat()))
        if action=='password' and data.get('remember') is True:
            credential = secrets.token_urlsafe(32)
            conn.execute('INSERT INTO remembered_logins(token_hash,user_id,password_version,expires_at) VALUES(?,?,?,?)',
                         (digest(credential),user['id'],user['salt'],(datetime.now()+timedelta(days=30)).isoformat()))
            result['credential'] = credential
        return {'ok': True, 'data': result}
