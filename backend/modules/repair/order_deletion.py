"""Role/status checked atomic deletion and retryable private video cleanup."""
from modules.repair.repair_unit_types import order_kind
from shared import order_videos
from core import concurrency
from datetime import datetime, timezone, timedelta
from modules.repair import repair_drafts


def initialize(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS deleted_video_cleanup(id TEXT PRIMARY KEY)')
    columns={r['name'] for r in conn.execute('PRAGMA table_info(orders)')}
    for name in ('deleted_at','deleted_by'):
        if name not in columns: conn.execute(f"ALTER TABLE orders ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")


def cleanup(app):
    # Queue rows survive a process crash between the database commit and unlink.
    folder = order_videos.root(app)
    with app.db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        candidates = conn.execute('SELECT id FROM deleted_video_cleanup').fetchall()
        retained = conn.execute('SELECT videos,fault_videos,repair_audit FROM orders').fetchall()
        retained += conn.execute('SELECT videos,deduction_videos,timeline FROM return_orders').fetchall()
        for item in candidates:
            vid = item['id']
            if not order_videos.ID.fullmatch(vid): continue
            if conn.execute('SELECT 1 FROM order_videos WHERE id=?', (vid,)).fetchone(): continue
            # Be conservative about historical/shared references; never delete them.
            if any(vid in str(value or '') for row in retained for value in row): continue
            try:
                (folder / vid).unlink(missing_ok=True)
                order_videos.video_compat.output_path(folder / vid).unlink(missing_ok=True)
                order_videos.video_compat.output_path(folder / vid,"webm").unlink(missing_ok=True)
            except OSError:
                continue
            conn.execute('DELETE FROM deleted_video_cleanup WHERE id=?', (vid,))
        return conn.execute('SELECT count(*) FROM deleted_video_cleanup').fetchone()[0]


def delete(app, user, data, workspace=False):
    if user['role'] not in (('service','repair','supplier') if workspace else ('admin',)): raise PermissionError('当前账号无权删除订单')
    items = data.get('orders')
    if data.get('confirm') is not True or not isinstance(items, list) or not 1 <= len(items) <= 500:
        raise ValueError('请确认要永久删除的订单，每次最多500条')
    if any(not isinstance(x, dict) or not isinstance(x.get('id'), str) or not x['id'] or not isinstance(x.get('version'), str) or not x['version'] for x in items):
        raise ValueError('订单信息不完整，请刷新后重新选择')
    if workspace and len(items)!=1: raise ValueError('请逐单确认删除')
    ids = [x['id'] for x in items]
    if len(set(ids)) != len(ids): raise ValueError('不能重复选择同一订单')
    with app.db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        concurrency.actor(conn,user)
        rows = []
        for item in items:
            row = conn.execute('SELECT * FROM orders WHERE id=?', (item['id'],)).fetchone()
            if not row: raise app.OrderConflict('部分订单已删除，请刷新后重新选择')
            repair_drafts.authorize(row,user,workspace)
            if workspace and user['role'] in ('repair','supplier') and (not user['supplier_id'] or row['supplier_id']!=user['supplier_id'] or order_kind(row)=='other'): raise PermissionError('无权删除其他维修单位订单')
            if user['role']!='admin' and row['status']==4: raise PermissionError('已完结订单仅管理员可以删除')
            if app.order_version(row) != item['version']: raise app.OrderConflict('订单已被更新，请刷新并核对后重新删除')
            rows.append(row)
        for row in rows:
            if workspace:
                if row['deleted_at']: raise app.OrderConflict('订单已删除')
                stamp=datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')
                conn.execute("UPDATE orders SET deleted_at=?,deleted_by=?,urgent=0,urgent_at='',urgent_by='',updated_at=? WHERE id=?",(stamp,user['account'],stamp,row['id']))
                app.master.audit(conn,'orders',row['id'],user,{}, {'action':'删除订单（保留记录）','tracking_no':row['tracking_no']})
                continue
            # Keep archived evidence readable even if the surviving order is later deleted.
            archives=conn.execute('SELECT id,fault_videos,videos,repair_audit FROM orders WHERE merged_into=?',(row['id'],)).fetchall()
            for video in conn.execute('SELECT id FROM order_videos WHERE order_id=?',(row['id'],)).fetchall():
                owner=next((a for a in archives if any(video['id'] in str(a[k] or '') for k in ('fault_videos','videos','repair_audit'))),None)
                if owner: conn.execute('UPDATE order_videos SET order_id=? WHERE id=?',(owner['id'],video['id']))
            videos = conn.execute('SELECT id FROM order_videos WHERE order_id=?', (row['id'],)).fetchall()
            conn.executemany('INSERT INTO deleted_video_cleanup(id) VALUES(?) ON CONFLICT DO NOTHING', [(x['id'],) for x in videos])
            conn.execute('DELETE FROM order_videos WHERE order_id=?', (row['id'],))
            conn.execute('DELETE FROM refunds WHERE tracking_no=?', (row['tracking_no'],))
            # All notes, images, messages, charges, invoices and their history are
            # embedded in this record. Independent payment/offline orders remain.
            conn.execute('DELETE FROM orders WHERE id=?', (row['id'],))
            app.master.audit(conn, 'orders', row['id'], user, {},
                             {'action': '永久删除订单', 'tracking_no': row['tracking_no'], 'order_no': row['order_no']})
    pending = cleanup(app)
    return {'deletedIds': ids, 'count': len(ids), 'pendingVideoCleanup': pending}


def delete_return(app, user, ident, data, expected):
    if user['role'] not in ('service','admin'): raise PermissionError('仅客服和管理员可以删除退货订单')
    if data.get('confirm') is not True: raise ValueError('请确认删除退货订单')
    with app.db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        concurrency.actor(conn,user)
        row=conn.execute('SELECT * FROM return_orders WHERE id=?',(ident,)).fetchone()
        if not row: raise app.OrderConflict('订单已删除，请重新读取列表')
        if user['role']!='admin' and row['status']=='completed': raise PermissionError('已完结订单仅管理员可以删除')
        concurrency.check(row,expected)
        if user['role']!='admin':
            if row['deleted_at']: raise app.OrderConflict('订单已删除')
            stamp=datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')
            conn.execute("UPDATE return_orders SET deleted_at=?,deleted_by=?,urgent=0,urgent_at='',urgent_by='',updated_at=?,row_revision=row_revision+1 WHERE id=?",(stamp,user['account'],stamp,ident))
            app.master.audit(conn,'returnOrders',ident,user,{}, {'action':'删除退货订单（保留记录）','tracking_no':row['tracking_no']})
            return {'deletedId':ident,'retained':True,'pendingVideoCleanup':0}
        videos=conn.execute("SELECT id FROM order_videos WHERE order_id=? AND kind IN ('return','return_deduction')",(ident,)).fetchall()
        conn.executemany('INSERT INTO deleted_video_cleanup(id) VALUES(?) ON CONFLICT DO NOTHING',[(v['id'],) for v in videos])
        conn.execute("DELETE FROM order_videos WHERE order_id=? AND kind IN ('return','return_deduction')",(ident,))
        conn.execute('DELETE FROM return_orders WHERE id=?',(ident,))
        app.master.audit(conn,'returnOrders',ident,user,{}, {'action':'永久删除退货订单','tracking_no':row['tracking_no'],'status':row['status'],'supplier_name':row['supplier_name']})
    pending=cleanup(app)
    return {'deletedId':ident,'pendingVideoCleanup':pending}
