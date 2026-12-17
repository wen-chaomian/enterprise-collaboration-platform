"""SQLite transaction helpers shared by the HTTP and offline order writers."""
import hashlib
import json
import re


class Replayed(Exception):
    def __init__(self, data, **extra):
        self.response={'ok':True,'data':data,**extra}


class Conflict(ValueError):
    pass


def version(row):
    if 'row_revision' in row.keys():
        return hashlib.sha256(f"{row['id']}:{row['row_revision']}".encode()).hexdigest()
    return hashlib.sha256(json.dumps(dict(row), sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def check(row, expected):
    if not expected:
        raise Conflict('缺少记录版本，请重新打开最新资料后提交；当前输入已保留')
    if not row or expected != version(row):
        raise Conflict('记录已被其他操作更新，当前输入已保留；请重新打开最新资料核对后提交')


def initialize(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS request_receipts(
        user_id INTEGER NOT NULL, request_key TEXT NOT NULL, scope TEXT NOT NULL,
        fingerprint TEXT NOT NULL, resource_id TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(user_id,request_key))''')
    conn.execute('CREATE TABLE IF NOT EXISTS sync_counters(scope TEXT PRIMARY KEY, revision INTEGER NOT NULL DEFAULT 0)')
    for table in ('orders','offline_orders','offline_customers','payment_requests','refunds','payment_suppliers','supplier_accounts','company_entities'):
        columns=[r['name'] for r in conn.execute(f'PRAGMA table_info({table})')]
        if 'row_revision' not in columns:
            conn.execute(f'ALTER TABLE {table} ADD COLUMN row_revision INTEGER NOT NULL DEFAULT 1')
        business=[c for c in columns if c not in ('row_revision','repair_seen_revision')]
        changed=' OR '.join(f'OLD.{column} IS NOT NEW.{column}' for column in business)
        conn.execute(f'DROP TRIGGER IF EXISTS revision_{table}')
        conn.execute(f'''CREATE TRIGGER revision_{table} AFTER UPDATE OF {','.join(business)} ON {table} WHEN {changed}
            BEGIN UPDATE {table} SET row_revision=OLD.row_revision+1 WHERE id=NEW.id; END''')
    for table in ('orders','offline_orders','offline_customers','payment_requests','refunds'):
        for event, refs in [('INSERT',('NEW',)),('DELETE',('OLD',)),('UPDATE',('OLD','NEW'))]:
            statements=[]
            for ref in refs:
                scopes=["'orders'",f"'unit:' || COALESCE({ref}.supplier_id,'')"] if table=='orders' else ([f"'offline:' || COALESCE({ref}.owner_user_id,'')"] if table.startswith('offline_') else [])
                scopes.append("'table:"+table+"'")
                for scope in scopes:
                    statements.append(f'INSERT INTO sync_counters(scope,revision) VALUES({scope},1) ON CONFLICT(scope) DO UPDATE SET revision=revision+1;')
            condition=" WHEN OLD.row_revision!=NEW.row_revision"+(" OR OLD.repair_seen_revision IS NOT NEW.repair_seen_revision" if table=='orders' else '') if event=='UPDATE' else ''
            conn.execute(f'DROP TRIGGER IF EXISTS sync_{table}_{event.lower()}')
            conn.execute(f'CREATE TRIGGER sync_{table}_{event.lower()} AFTER {event} ON {table}{condition} BEGIN '+''.join(statements)+' END')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_orders_unit_updated ON orders(supplier_id,updated_at DESC)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_orders_updated ON orders(updated_at DESC)')


def counter(conn, scope):
    row=conn.execute('SELECT revision FROM sync_counters WHERE scope=?',(scope,)).fetchone()
    return row[0] if row else 0


def message_read_revision(conn,user):
    personal=counter(conn,'message-read:'+str(user['id']))
    if user['role']!='service':return personal
    team=conn.execute("SELECT revision FROM cache_revisions WHERE table_name='order_update_counts'").fetchone()
    return [personal,team[0] if team else None]


def replay(conn, user, key, scope, payload):
    # Old clients can still create records; current clients always attach a key.
    if not key:
        return None
    if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,100}',key):
        raise ValueError('提交标识无效，请重新打开表单')
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    row=conn.execute('SELECT * FROM request_receipts WHERE user_id=? AND request_key=?',(user['id'],key)).fetchone()
    if row:
        if row['scope']!=scope or row['fingerprint']!=digest:
            raise Conflict('该次提交的内容已变化，请先核对上次提交结果')
        return row['resource_id']
    return None


def remember(conn,user,key,scope,payload,ident):
    if key:
        digest=hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        conn.execute('INSERT INTO request_receipts(user_id,request_key,scope,fingerprint,resource_id) VALUES(?,?,?,?,?)',
                     (user['id'],key,scope,digest,ident))


def replay_row(conn,table,ident):
    row=conn.execute(f'SELECT * FROM {table} WHERE id=?',(ident,)).fetchone()
    if not row:
        raise Conflict('该次提交已成功，但记录随后已被删除；请核对后另行新建')
    return row


def actor(conn, user):
    fresh=conn.execute('SELECT role,supplier_id,enabled,approved,account FROM users WHERE id=?',(user['id'],)).fetchone()
    if not fresh or not fresh['enabled'] or not fresh['approved'] or fresh['role']!=user['role'] or fresh['supplier_id']!=user['supplier_id'] or fresh['account']!=user['account']:
        raise PermissionError('账号权限已变化，请先登录后重新操作')
