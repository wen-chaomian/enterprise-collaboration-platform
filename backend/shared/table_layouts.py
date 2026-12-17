"""Per-user table presentation preferences, never business/order data."""
import json


def init(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS user_return_columns(user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, preferences TEXT NOT NULL)")
    conn.execute("CREATE TABLE IF NOT EXISTS user_repair_time_columns(user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, preferences TEXT NOT NULL)")
    conn.execute('''CREATE TABLE IF NOT EXISTS user_table_layouts (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        platform TEXT NOT NULL, table_key TEXT NOT NULL, layout TEXT NOT NULL,
        PRIMARY KEY(user_id, platform, table_key))''')


def platform(value):
    if value not in ('admin', 'service', 'repair', 'supplier', 'finance', 'cashier', 'purchase', 'research', 'tax'):
        raise ValueError('无效的平台')
    return value


def read(conn, user, area):
    area=platform(area)
    return {r['table_key']:json.loads(r['layout']) for r in conn.execute(
        'SELECT table_key,layout FROM user_table_layouts WHERE user_id=? AND platform=?', (user['id'],area))}


def save(conn, user, data):
    area=platform(data.get('platform'))
    key=data.get('tableKey'); layout=data.get('layout')
    if not isinstance(key,str) or not 1<=len(key)<=2000 or not isinstance(layout,dict):
        raise ValueError('列表设置格式不正确')
    order=layout.get('order'); gaps=layout.get('gaps',{})
    if not isinstance(order,list) or not 2<=len(order)<=80 or any(not isinstance(k,str) or not 1<=len(k)<=200 for k in order) or len(set(order))!=len(order):
        raise ValueError('列顺序格式不正确')
    if not isinstance(gaps,dict) or any(k not in order or isinstance(v,bool) or not isinstance(v,(int,float)) or not -64<=v<=1200 for k,v in gaps.items()):
        raise ValueError('列间距格式不正确')
    clean={'order':order,'gaps':{k:round(v) for k,v in gaps.items()}}
    conn.execute('INSERT INTO user_table_layouts(user_id,platform,table_key,layout) VALUES(?,?,?,?) ON CONFLICT(user_id,platform,table_key) DO UPDATE SET layout=excluded.layout',
                 (user['id'],area,key,json.dumps(clean,ensure_ascii=False)))
    return clean


def repair_times(conn, user, values=None):
    if user['role'] not in ('repair', 'supplier'):
        raise PermissionError('仅维修账号可以设置时间列')
    if values is not None:
        if not isinstance(values, dict) or set(values) != {'createdAt','supplierReceivedAt'} or any(type(v) is not bool for v in values.values()):
            raise ValueError('时间列设置格式不正确')
        conn.execute('INSERT INTO user_repair_time_columns(user_id,preferences) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET preferences=excluded.preferences', (user['id'],json.dumps(values)))
        return values
    row=conn.execute('SELECT preferences FROM user_repair_time_columns WHERE user_id=?',(user['id'],)).fetchone()
    return json.loads(row['preferences']) if row else {'createdAt':True,'supplierReceivedAt':True}


def return_columns(conn, user, values=None):
    if user['role'] not in ('repair', 'supplier'):
        raise PermissionError('仅维修账号可以设置退货显示字段')
    if values is not None:
        if not isinstance(values, dict) or set(values) != {'originalOrderInfo', 'reason'} or any(type(v) is not bool for v in values.values()):
            raise ValueError('退货显示字段设置格式不正确')
        conn.execute('INSERT INTO user_return_columns(user_id,preferences) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET preferences=excluded.preferences', (user['id'],json.dumps(values)))
        return values
    row=conn.execute('SELECT preferences FROM user_return_columns WHERE user_id=?',(user['id'],)).fetchone()
    return json.loads(row['preferences']) if row else {'originalOrderInfo':False,'reason':False}
