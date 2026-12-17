from contextlib import nullcontext
"""Private, week-scoped finance reports and plans."""
from datetime import date, timedelta
import uuid
from shared import list_sort
from modules.work import finance_tasks


def init(conn):
    conn.executescript('''CREATE TABLE IF NOT EXISTS finance_weekly (
      id TEXT PRIMARY KEY, owner_user_id INTEGER NOT NULL, kind TEXT NOT NULL,
      week_start TEXT NOT NULL, name TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
      completed INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL DEFAULT '');
      CREATE INDEX IF NOT EXISTS finance_weekly_scope ON finance_weekly(owner_user_id,kind,week_start);''')


def week(value):
    try:
        day = date.fromisoformat(value)
        if day.weekday() != 0 or not 1900 <= day.year <= 2200: raise ValueError()
        return day
    except (ValueError, TypeError):
        raise ValueError('请选择有效周次')


def handle(app, user, method, data, _conn=None):
    if user['role'] not in ('finance','tax'): raise PermissionError('仅财务与财税账号可以使用工作周报与计划')
    with (nullcontext(_conn) if _conn is not None else app.db()) as conn:
        fresh = conn.execute('SELECT * FROM users WHERE id=?', (user['id'],)).fetchone()
        finance_tasks.require(fresh, 'weekly')
        if method == 'GET':
            start = week(data.get('week', ''))
            kind = data.get('kind')
            if kind not in ('work', 'plan'): raise ValueError('请选择子模块')
            page = max(1, int(data.get('page', 1)))
            scope = (user['id'], kind, start.isoformat())
            total = conn.execute('SELECT COUNT(*) FROM finance_weekly WHERE owner_user_id=? AND kind=? AND week_start=?', scope).fetchone()[0]
            page = min(page, max(1, (total + 99)//100))
            ordering=list_sort.ordering(conn,data.get('sortRules'),{'name':'name',**({'completed':'completed'} if kind=='work' else {})},fallback='rowid DESC')
            rows = conn.execute('SELECT * FROM finance_weekly WHERE owner_user_id=? AND kind=? AND week_start=? ORDER BY '+ordering+' LIMIT 100 OFFSET ?', (*scope, (page-1)*100))
            return {'items': [dict(r) for r in rows], 'total': total, 'page': page}
        if _conn is None and 'changes' in data:
            changes = data['changes']
            if not isinstance(changes, list) or len(changes) > 1000: raise ValueError('批量修改数据不正确')
            ids = [x.get('id') for x in changes if isinstance(x, dict)]
            if len(ids) != len(changes) or not all(ids) or len(set(ids)) != len(ids): raise ValueError('批量修改记录不正确')
            conn.execute('BEGIN IMMEDIATE')
            for change in changes: handle(app, user, 'POST', change, conn)
            return {'saved': len(changes)}
        if not conn.in_transaction: conn.execute('BEGIN IMMEDIATE')
        ident = data.get('id')
        old = conn.execute('SELECT * FROM finance_weekly WHERE id=? AND owner_user_id=?', (ident, user['id'])).fetchone() if ident else None
        if ident and not old: raise ValueError('记录不存在，请刷新')
        if data.get('delete') is True:
            if not old: raise ValueError('请选择要删除的记录')
            conn.execute('DELETE FROM finance_weekly WHERE id=? AND owner_user_id=?', (ident, user['id']))
            app.master.audit(conn, 'finance_weekly', ident, user, dict(old), {})
            return {'deleted': True}
        values = dict(old) if old else {'kind': data.get('kind'), 'week_start': week(data.get('week_start', '')).isoformat(), 'detail': '', 'completed': 0, 'reason': ''}
        for key in ('name', 'detail', 'reason'):
            if key in data: values[key] = str(data[key]).strip()
        if not values.get('name'): raise ValueError('请填写工作事项或工作重点')
        if any(len(values[k]) > 5000 for k in ('name', 'detail', 'reason')): raise ValueError('单个字段最多5000字')
        if values['kind'] not in ('work', 'plan'): raise ValueError('请选择子模块')
        if 'completed' in data:
            if not isinstance(data['completed'], bool): raise ValueError('完成状态不正确')
            values['completed'] = int(data['completed'])
        keys = ('kind', 'week_start', 'name', 'detail', 'completed', 'reason')
        if old:
            conn.execute('UPDATE finance_weekly SET '+','.join(k+'=?' for k in keys)+' WHERE id=? AND owner_user_id=?', (*(values[k] for k in keys), ident, user['id']))
        else:
            ident = uuid.uuid4().hex
            conn.execute('INSERT INTO finance_weekly(id,owner_user_id,'+','.join(keys)+') VALUES(?,?,?,?,?,?,?,?)', (ident,user['id'],*(values[k] for k in keys)))
        result = dict(conn.execute('SELECT * FROM finance_weekly WHERE id=?', (ident,)).fetchone())
        app.master.audit(conn, 'finance_weekly', ident, user, dict(old) if old else {}, result)
        return result
