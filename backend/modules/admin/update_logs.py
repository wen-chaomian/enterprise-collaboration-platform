"""Administrator-published release notes and per-account read receipts."""
import re
import uuid


def initialize(conn):
    conn.executescript('''
    CREATE TABLE IF NOT EXISTS update_logs(
        id TEXT PRIMARY KEY, title TEXT NOT NULL, content TEXT NOT NULL,
        audience TEXT NOT NULL, status TEXT NOT NULL, revision INTEGER NOT NULL,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL, published_at TEXT,
        updated_by INTEGER NOT NULL, deleted INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS update_log_reads(
        user_id INTEGER NOT NULL, log_id TEXT NOT NULL, revision INTEGER NOT NULL,
        PRIMARY KEY(user_id,log_id));
    ''')


class UpdateLogs:
    def __init__(self, db, now, conflict):
        self.db, self.now, self.conflict = db, now, conflict

    @staticmethod
    def audience(user):
        if user['role'] in ('service','finance','cashier','purchase','research','boss','tax'): return user['role']
        raise PermissionError('当前账号无权查看更新日志')

    @staticmethod
    def admin(user):
        if user['role'] != 'admin': raise PermissionError('仅管理员可管理更新日志')

    def list(self, user, admin=False):
        if admin:
            self.admin(user)
            with self.db() as conn:
                return [dict(r) for r in conn.execute('SELECT * FROM update_logs WHERE deleted=0 ORDER BY updated_at DESC,id DESC')]
        audience = self.audience(user)
        with self.db() as conn:
            from core.read_cache import table_projection
            rows=table_projection(conn,('update_logs',),'published-logs',audience,1800,lambda:[
                dict(r) for r in conn.execute("""SELECT id,title,content,audience,revision,published_at
                FROM update_logs WHERE deleted=0 AND status='published' AND audience IN ('all',?)
                ORDER BY published_at DESC,id DESC""",(audience,))])
            seen={r['log_id']:r['revision'] for r in conn.execute(
                'SELECT log_id,revision FROM update_log_reads WHERE user_id=?',(user['id'],))}
        items=[{**r,'unread':int(seen.get(r['id'],0)<r['revision'])} for r in rows]
        return {'items': items, 'unread': sum(r['unread'] for r in items)}

    def save(self, user, data):
        self.admin(user)
        ident = str(data.get('id') or uuid.uuid4().hex)
        if not re.fullmatch(r'[a-f0-9]{32}', ident): raise ValueError('更新日志编号不正确')
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            old = conn.execute('SELECT * FROM update_logs WHERE id=?', (ident,)).fetchone()
            expected = data.get('revision', 0)
            if (old and (old['deleted'] or expected != old['revision'])) or (not old and expected != 0):
                raise self.conflict('更新日志已有变更，请关闭后重新打开核对')
            now = self.now()
            if data.get('action') == 'delete':
                if not old: raise ValueError('更新日志不存在')
                conn.execute('UPDATE update_logs SET deleted=1,revision=revision+1,updated_at=?,updated_by=? WHERE id=?', (now,user['id'],ident))
                return {'id': ident}
            title = str(data.get('title') or '').strip()
            content = str(data.get('content') or '').strip()
            audience, status = data.get('audience'), data.get('status')
            if not title or len(title)>120: raise ValueError('标题须为1至120字')
            if len(content)>20000: raise ValueError('正文不能超过20000字')
            if status not in ('draft','published') or audience not in ('all','service','repair','finance','cashier','purchase','research','boss','tax'):
                raise ValueError('请选择正确的状态和展示范围')
            if status=='published' and not content: raise ValueError('发布前请填写更新内容')
            published = (old['published_at'] if old and old['status']=='published' else now) if status=='published' else None
            revision = old['revision']+1 if old else 1
            if old:
                conn.execute('''UPDATE update_logs SET title=?,content=?,audience=?,status=?,revision=?,
                    updated_at=?,published_at=?,updated_by=? WHERE id=?''',
                    (title,content,audience,status,revision,now,published,user['id'],ident))
            else:
                conn.execute('INSERT INTO update_logs VALUES(?,?,?,?,?,?,?,?,?,?,0)',
                             (ident,title,content,audience,status,revision,now,now,published,user['id']))
            return dict(conn.execute('SELECT * FROM update_logs WHERE id=?',(ident,)).fetchone())

    def read(self, user, data):
        audience = self.audience(user)
        items = data.get('items')
        if not isinstance(items,list) or len(items)>1000: raise ValueError('已读记录格式不正确')
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            for item in items:
                if not isinstance(item,dict): raise ValueError('已读记录格式不正确')
                row = conn.execute("SELECT * FROM update_logs WHERE id=? AND deleted=0 AND status='published' AND audience IN ('all',?)",(str(item.get('id','')),audience)).fetchone()
                # An edit published while the reader was open must remain unread.
                revision = item.get('revision')
                if not row or type(revision) is not int or not 0<revision<=row['revision']: continue
                conn.execute('''INSERT INTO update_log_reads VALUES(?,?,?) ON CONFLICT(user_id,log_id)
                    DO UPDATE SET revision=CASE WHEN update_log_reads.revision>excluded.revision THEN update_log_reads.revision ELSE excluded.revision END''',(user['id'],row['id'],revision))
        return {'ok': True}
