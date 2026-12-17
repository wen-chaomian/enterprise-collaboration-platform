from modules.repair.repair_unit_types import order_kind
from modules.repair import repair_drafts
from shared import video_compat
"""Private, immutable order videos. Pending uploads are attached with the inspection transaction."""
import json
import os
from pathlib import Path
import re
import secrets
import time
from urllib.parse import parse_qs, urlparse

MAX_BYTES = 150 * 1024 * 1024
MAX_VIDEOS = 3
ID = re.compile(r'^[a-f0-9]{32}$')


def initialize(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS order_videos(
        id TEXT PRIMARY KEY, order_id TEXT NOT NULL, uploader_id INTEGER NOT NULL,
        name TEXT NOT NULL, mime TEXT NOT NULL, size INTEGER NOT NULL,
        created_at REAL NOT NULL, attached INTEGER NOT NULL DEFAULT 0)''')
    conn.execute('CREATE INDEX IF NOT EXISTS order_videos_order ON order_videos(order_id)')
    if 'kind' not in {row[1] for row in conn.execute('PRAGMA table_info(order_videos)')}:
        conn.execute("ALTER TABLE order_videos ADD COLUMN kind TEXT NOT NULL DEFAULT 'inspection'")


def root(app):
    return Path(os.environ.get('AFTER_SALES_VIDEO_DIR', str(app.DB_PATH.parent / 'videos')))


def authorize(conn, oid, user, write=False):
    roles = ('repair', 'supplier') if write else ('service', 'admin', 'repair', 'supplier')
    if user['role'] not in roles: raise PermissionError('无权访问工单视频')
    row = conn.execute('SELECT * FROM orders WHERE id=?', (oid,)).fetchone()
    if not row: raise ValueError('工单不存在')
    repair_drafts.authorize(row,user,write)
    if user['role'] in ('repair', 'supplier') and (row['supplier_id'] != user['supplier_id'] or order_kind(row) == 'other'):
        raise PermissionError('无权访问其他维修单位工单视频')
    return row


def public(row):
    return {k: row[k] for k in ('id', 'name', 'mime', 'size')}


def attach(conn, oid, items, user):
    if not isinstance(items, list) or len(items) > MAX_VIDEOS: raise ValueError('每单检测视频最多3段')
    result, seen = [], set()
    for item in items:
        vid = item.get('id', '') if isinstance(item, dict) else item
        if not isinstance(vid, str) or not ID.fullmatch(vid) or vid in seen: raise ValueError('视频引用格式不正确/重复')
        row = conn.execute("SELECT * FROM order_videos WHERE id=? AND order_id=? AND kind='inspection'", (vid, oid)).fetchone()
        if not row or (not row['attached'] and row['uploader_id'] != user['id']): raise PermissionError('视频不属于此工单/当前上传人')
        conn.execute('UPDATE order_videos SET attached=1 WHERE id=?', (vid,))
        seen.add(vid); result.append(public(row))
    return json.dumps(result, ensure_ascii=False)


def attach_fault(conn, oid, items, user):
    """Keep videos from this order and bind new service drafts atomically."""
    if not isinstance(items, list) or len(items) > MAX_VIDEOS: raise ValueError('故障视频最多3个')
    result, seen = [], set()
    for item in items:
        vid = item.get('id', '') if isinstance(item, dict) else item
        if not isinstance(vid, str) or not ID.fullmatch(vid) or vid in seen: raise ValueError('视频引用格式不正确/重复')
        row = conn.execute("SELECT * FROM order_videos WHERE id=? AND kind='fault' AND ((order_id=? AND attached=1) OR (order_id='' AND attached=0 AND uploader_id=?))", (vid, oid, user['id'])).fetchone()
        if not row: raise PermissionError('故障视频不属于此工单/当前上传人')
        conn.execute('UPDATE order_videos SET order_id=?,attached=1 WHERE id=?', (oid, vid))
        seen.add(vid); result.append(public(row))
    return json.dumps(result, ensure_ascii=False)


def attach_return(conn, oid, items, user, kind='return'):
    if not isinstance(items, list) or len(items) > MAX_VIDEOS: raise ValueError('退货视频最多3个')
    result, seen = [], set()
    for item in items:
        vid = item.get('id', '') if isinstance(item, dict) else item
        if not isinstance(vid, str) or not ID.fullmatch(vid) or vid in seen: raise ValueError('视频引用格式不正确/重复')
        draft_order=oid if kind=='return_deduction' else ''
        row = conn.execute("SELECT * FROM order_videos WHERE id=? AND kind=? AND ((order_id=? AND attached=1) OR (order_id=? AND attached=0 AND uploader_id=?))", (vid, kind, oid, draft_order, user['id'])).fetchone()
        if not row: raise PermissionError('退货视频不属于此订单/当前上传人')
        conn.execute('UPDATE order_videos SET order_id=?,attached=1 WHERE id=?', (oid, vid))
        seen.add(vid); result.append(public(row))
    return json.dumps(result, ensure_ascii=False)


def cleanup(app):
    # Only abandoned uploads expire; attached and historical videos are never deleted here.
    folder = root(app)
    with app.db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        stale = conn.execute('SELECT id FROM order_videos WHERE attached=0 AND created_at<?', (time.time()-86400,)).fetchall()
        for row in stale:
            if ID.fullmatch(row['id']):
                (folder / row['id']).unlink(missing_ok=True)
                video_compat.output_path(folder / row['id']).unlink(missing_ok=True)
                video_compat.output_path(folder / row['id'],'webm').unlink(missing_ok=True)
        conn.execute('DELETE FROM order_videos WHERE attached=0 AND created_at<?', (time.time()-86400,))
    if folder.exists():
        for path in folder.iterdir():
            if path.name.endswith('.part') and path.stat().st_mtime < time.time()-86400: path.unlink(missing_ok=True)


def upload(handler, app, oid=None, kind=None):
    fault = oid is None
    roles = {'service'} if fault else {'repair', 'supplier'}
    user = handler.require_user(roles)
    if fault: oid = ''
    elif kind=='return_deduction':
        with app.db() as conn:
            row=app.returns.row(conn,user,oid)
            if row['deleted_at'] or row['status'] not in ('waiting','negotiating'): raise ValueError('已完结的退货单不能上传扣费视频')
    else:
        with app.db() as conn:
            row = authorize(conn, oid, user, write=True)
            handler.check_order_version(row)
    if handler.headers.get('Transfer-Encoding'): raise ValueError('请使用固定长度上传视频')
    size = int(handler.headers.get('Content-Length', '0'))
    if not 12 <= size <= MAX_BYTES: raise ValueError('视频大小须大于0且不超过150MB')
    name = parse_qs(urlparse(handler.path).query).get('name', ['检测视频.mp4'])[0]
    name = name.replace('\\', '/').rsplit('/', 1)[-1][:100]
    ext = Path(name).suffix.lower()
    if ext not in ('.mp4', '.mov'): raise ValueError('请上传MP4/MOV视频')
    mime = 'video/quicktime' if ext == '.mov' else 'video/mp4'
    cleanup(app)
    folder = root(app); folder.mkdir(parents=True, exist_ok=True, mode=0o750)
    vid = secrets.token_hex(16); partial = folder / (vid + '.part'); target = folder / vid
    committed = False
    try:
        if getattr(handler, 'connection', None): handler.connection.settimeout(180)
        with partial.open('xb') as output:
            remaining = size
            while remaining:
                block = handler.rfile.read(min(256 * 1024, remaining))
                if not block: raise ValueError('视频上传中断，请重试')
                if remaining == size and (len(block) < 12 or block[4:8] != b'ftyp'):
                    raise ValueError('文件不是有效的MP4/MOV容器，请重新导出视频')
                output.write(block); remaining -= len(block)
            output.flush(); os.fsync(output.fileno())
        partial.rename(target)
        with app.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            fresh = handler.require_user(roles)
            if kind=='return_deduction':
                row=app.returns.row(conn,fresh,oid)
                if row['deleted_at'] or row['status'] not in ('waiting','negotiating'): raise ValueError('退货单状态已改变，请重新打开订单')
            elif not fault: authorize(conn, oid, fresh, write=True)
            count = conn.execute('SELECT count(*) FROM order_videos WHERE order_id=? AND uploader_id=? AND attached=0', (oid, fresh['id'])).fetchone()[0]
            if count >= 9: raise ValueError('未提交的视频过多，请先完成当前表单/24小时后重试')
            conn.execute('INSERT INTO order_videos(id,order_id,uploader_id,name,mime,size,created_at,kind) VALUES(?,?,?,?,?,?,?,?)', (vid, oid, fresh['id'], name, mime, size, time.time(), kind or ('fault' if fault else 'inspection')))
        committed = True
        video_compat.prepare(target)
        return handler.send_json({'ok': True, 'data': {'id': vid, 'name': name, 'mime': mime, 'size': size}})
    finally:
        partial.unlink(missing_ok=True)
        if not committed: target.unlink(missing_ok=True)


def serve(handler, app, oid, vid, returns=False, finance=False):
    if not ID.fullmatch(vid): raise ValueError('视频不存在')
    user = handler.require_user(({'finance'} if returns else {'finance','tax'}) if finance else {'service', 'admin', 'repair', 'supplier'})
    with app.db() as conn:
        if returns:
            if finance:
                from modules.payments.finance_orders import return_row
                order = return_row(conn,user,oid)
            else:
                order = app.returns.row(conn, user, oid)
            row = conn.execute("SELECT * FROM order_videos WHERE id=? AND order_id=? AND kind IN ('return','return_deduction')", (vid, oid)).fetchone()
            visible=json.loads(order['videos'])+json.loads(order['deduction_videos'])
            for event in json.loads(order['timeline']): visible+=event.get('deduction_videos',[])
            if vid not in {v['id'] for v in visible}: raise PermissionError('视频未在此退货单中')
        else:
            if finance:
                from modules.payments.finance_orders import repair_row
                order=repair_row(conn,user,oid)
            else:
                order=authorize(conn, oid, user)
            video_owner=order['merged_into'] or oid
            row = conn.execute("SELECT * FROM order_videos WHERE id=? AND order_id IN (?,?) AND kind NOT IN ('return','return_deduction')", (vid, video_owner, oid)).fetchone()
    if not row or (not row['attached'] and row['uploader_id'] != user['id']): raise PermissionError('视频尚未提交/无权查看')
    path = root(app) / vid
    if path.is_symlink() or not path.is_file(): raise ValueError('视频文件缺失，请联系管理员检查视频备份')
    playback = parse_qs(urlparse(handler.path).query).get('playback') == ['1']
    if playback:
        format = parse_qs(urlparse(handler.path).query).get('format',['mp4'])[0]
        converted, error = video_compat.prepare(path, format)
        if error: return handler.send_json({'ok':False,'message':error},503)
        if converted is None: return handler.send_json({'ok':True,'processing':True,'message':'正在准备兼容视频…'},202)
        path = converted
    size = path.stat().st_size; start, end, status = 0, size-1, 200
    range_header = handler.headers.get('Range')
    if range_header:
        match = re.fullmatch(r'bytes=(\d*)-(\d*)', range_header)
        if not match or not any(match.groups()): raise ValueError('视频范围请求不正确')
        a, b = match.groups()
        start = int(a) if a else max(0, size-int(b))
        end = min(int(b), size-1) if a and b else size-1
        if start > end or start >= size:
            handler.send_response(416); handler.send_header('Content-Range', f'bytes */{size}'); handler.send_header('Content-Length','0'); handler.end_headers(); return
        status = 206
    with path.open('rb') as stream:
        handler.send_response(status)
        handler.send_header('Content-Type', ('video/webm' if format=='webm' else 'video/mp4') if playback else row['mime'])
        handler.send_header('Content-Length', str(end-start+1))
        handler.send_header('Accept-Ranges', 'bytes')
        handler.send_header('Cache-Control', 'no-store')
        handler.send_header('X-Content-Type-Options', 'nosniff')
        handler.send_header('Content-Disposition', 'attachment; filename="video' + ('.'+format if playback else '.mov' if row['mime']=='video/quicktime' else '.mp4') + '"')
        if status == 206: handler.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        handler.end_headers()
        stream.seek(start); remaining = end-start+1
        while remaining:
            block = stream.read(min(256*1024, remaining))
            if not block: break
            handler.wfile.write(block); remaining -= len(block)
