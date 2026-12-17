"""Admin-only, temporary full snapshots. No changes to the live database.

Writers are excluded only while SQLite is snapshotted and immutable videos are
pinned. Compression/hashing/downloads run after releasing the SQLite lock.
"""
from contextlib import closing
import errno
import fcntl
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import tarfile
import tempfile
import threading
import time
from urllib.parse import quote

from shared import order_videos
from core import tracking_numbers

TTL = 3600
ID = re.compile(r'^[a-f0-9]{32}$')


def digest(path):
    checksum = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            checksum.update(block)
    return checksum.hexdigest()


def without_media(value):
    """Remove media payloads, including legacy nested JSON in logs; retain PDFs/text."""
    if isinstance(value, dict):
        if any(isinstance(value.get(k), str) and value[k].lower().startswith(('data:image/', 'data:video/', 'image/', 'video/')) for k in ('data', 'mime', 'type', 'src', 'url')):
            return None
        return {k: ([] if k in ('videos', 'faultVideos', 'fault_videos', 'deductionVideos', 'deduction_videos') and isinstance(v, list) else without_media(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [clean for item in value if (clean := without_media(item)) is not None]
    if isinstance(value, str):
        if value.lower().startswith(('data:image/', 'data:video/')):
            return None
        if value.startswith(('{', '[')):
            try:
                decoded = json.loads(value)
                clean = without_media(decoded)
                if clean != decoded:
                    return json.dumps(clean, ensure_ascii=False)
            except (ValueError, TypeError):
                pass
    return value


def strip_media(path):
    # Only the disposable snapshot is opened here. Disable triggers while scrubbing
    # so business timestamps, revisions and modification records remain unchanged.
    with closing(sqlite3.connect(path)) as conn:
        conn.create_function('ACCOUNT_KEY', 1, lambda v: str(v or '').strip().casefold(), deterministic=True)
        conn.create_function('TRACKING_KEY', 1, tracking_numbers.key, deterministic=True)
        conn.execute('PRAGMA secure_delete=ON')
        triggers = conn.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger'").fetchall()
        quote_name = lambda name: '"' + name.replace('"', '""') + '"'
        for name, _ in triggers:
            conn.execute('DROP TRIGGER ' + quote_name(name))
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        for table in tables:
            if table in ('order_videos', 'deleted_video_cleanup'):
                conn.execute('DELETE FROM ' + quote_name(table))
                continue
            columns = [r[1] for r in conn.execute('PRAGMA table_info(' + quote_name(table) + ')')]
            for row in conn.execute('SELECT rowid,* FROM ' + quote_name(table)):
                changes = {}
                for col, value in zip(columns, row[1:]):
                    if not isinstance(value, str):
                        continue
                    # Video arrays can contain old IDs without MIME metadata.
                    if col in ('videos', 'fault_videos', 'deduction_videos'):
                        clean = '[]'
                    else:
                        clean = without_media(value)
                        if clean is None:
                            clean = ''
                    if clean != value:
                        changes[col] = clean
                if changes:
                    conn.execute('UPDATE ' + quote_name(table) + ' SET ' + ','.join(quote_name(c)+'=?' for c in changes) + ' WHERE rowid=?', (*changes.values(), row[0]))
        for _, sql in triggers:
            conn.execute(sql)
        conn.commit()
        # Rebuild pages: excluded payloads must not remain in free database space.
        conn.execute('VACUUM')


class Backups:
    def __init__(self):
        self.lock = threading.RLock()
        self.jobs = {}

    def _cleanup(self):
        for ident, job in list(self.jobs.items()):
            if job.get('expires', float('inf')) < time.time() and not job['readers']:
                shutil.rmtree(job['work'], ignore_errors=True)
                job['lease'].close()
                del self.jobs[ident]

    def _reap_abandoned(self, parent):
        # A crash/restart must not leave full customer data consuming disk forever.
        # The OS releases flock on exit; active jobs/downloads retain their lease.
        for work in parent.glob('.data-backup-*'):
            if work.is_symlink() or not work.is_dir() or work.stat().st_mtime > time.time() - TTL:
                continue
            try:
                with (work / '.lease').open('a+b') as lease:
                    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    shutil.rmtree(work)
            except OSError:
                continue

    def _public(self, job):
        return {key: job[key] for key in ('id', 'kind', 'state', 'message', 'folderName', 'filename', 'size', 'checksum', 'createdAt') if key in job}

    def start(self, app, user, key, kind="full"):
        if kind not in ("full", "light"):
            raise ValueError("备份类型无效")
        if not isinstance(key, str) or not ID.fullmatch(key):
            raise ValueError('备份请求标识无效，请重试')
        with self.lock:
            self._cleanup()
            scope = getattr(app,'DATABASE_URL','') or str(app.DB_PATH.resolve())
            for job in self.jobs.values():
                if job['scope'] == scope and job['kind'] == kind and (job['state'] == 'working' or (job['key'] == key and job['user'] == user['id'])):
                    return self._public(job)
            # Bound disk use even if a client repeatedly requests new snapshots.
            ready = [j for j in self.jobs.values() if j['scope'] == scope and j['state'] == 'ready']
            if len(ready) >= 3:
                idle = [j for j in ready if not j['readers']]
                if not idle:
                    raise ValueError('已有3份备份正在下载，请完成下载后重试')
                oldest = min(idle, key=lambda j: j['expires'])
                shutil.rmtree(oldest['work'], ignore_errors=True)
                oldest['lease'].close()
                del self.jobs[oldest['id']]
            app.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
            self._reap_abandoned(app.DB_PATH.parent)
            work = Path(tempfile.mkdtemp(prefix='.data-backup-', dir=app.DB_PATH.parent))
            lease = (work / '.lease').open('a+b')
            fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
            ident = secrets.token_hex(16)
            job = dict(id=ident, key=key, kind=kind, user=user['id'], scope=scope, work=work,
                       state='working', message='正在生成数据库快照…', readers=0, lease=lease)
            self.jobs[ident] = job
            threading.Thread(target=self._build, args=(app, job), daemon=True).start()
            return self._public(job)

    def _update(self, job, **values):
        with self.lock:
            job.update(values)

    def _snapshot(self, app, stage, light=False):
        target = stage / 'after_sales.db'
        videos = stage / 'videos'
        if not light:
            videos.mkdir()
        folder = order_videos.root(app)
        # All supported video deletion paths acquire BEGIN IMMEDIATE as well.
        with app.db() as guard:
            guard.execute('BEGIN IMMEDIATE')
            stamp = app.beijing_now()
            with closing(app.db()) as source, closing(sqlite3.connect(target)) as dest:
                source.backup(dest)
                dest.execute('PRAGMA journal_mode=DELETE')
                if light:
                    return stamp
                registered = dict(dest.execute('SELECT id,size FROM order_videos'))
            paths = {p.name: p for p in folder.iterdir() if ID.fullmatch(p.name)} if folder.exists() else {}
            if set(registered) - set(paths):
                raise ValueError('有视频文件缺失，无法生成完整备份，请先检查服务器附件')
            for ident, path in paths.items():
                if path.is_symlink() or not path.is_file():
                    raise ValueError('视频文件异常，无法生成完整备份')
                if ident in registered and path.stat().st_size != registered[ident]:
                    raise ValueError('视频文件大小不符，无法生成完整备份')
                try:
                    os.link(path, videos / ident)
                except OSError as error:
                    if error.errno not in (errno.EXDEV, errno.EPERM, errno.EOPNOTSUPP):
                        raise
                    shutil.copyfile(path, videos / ident)
        return stamp

    def _build(self, app, job):
        stage = job['work'] / 'snapshot'
        try:
            stage.mkdir()
            light = job['kind'] == 'light'
            postgres=bool(getattr(app,'DATABASE_URL',''))
            if postgres:
                from modules.admin.postgres_backup import snapshot
                stamp,counts=snapshot(app,stage,light)
            else:
                stamp = self._snapshot(app, stage, light=True) if light else self._snapshot(app, stage)
                if light:
                    self._update(job, message='正在移除备份副本中的图片和视频…')
                    strip_media(stage / 'after_sales.db')
                self._update(job, message='正在校验数据库和附件…')
                with closing(sqlite3.connect(stage / 'after_sales.db')) as conn:
                    conn.create_function('ACCOUNT_KEY', 1, lambda v: str(v or '').strip().casefold(), deterministic=True)
                    if [r[0] for r in conn.execute('PRAGMA integrity_check')] != ['ok']:
                        raise ValueError('数据库完整性检查未通过，备份已停止')
                    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
                    counts = {name: conn.execute('SELECT count(*) FROM "' + name.replace('"', '""') + '"').fetchone()[0] for name in tables}
            files = {str(p.relative_to(stage)): digest(p) for p in sorted(stage.rglob('*')) if p.is_file()}
            manifest = {'formatVersion': 2 if postgres else 1, 'database': 'postgresql' if postgres else 'sqlite', 'backupType': job['kind'], 'createdAt': stamp.isoformat(), 'counts': counts, 'files': files,
                        'contents': ('轻量SQLite业务数据备份，不含图片和视频；保留PDF附件。无法恢复被排除的图片和视频。' if light else '完整SQLite数据库（含库内图片）及全部已保存的视频文件；不包含正在上传的临时文件。')}
            if postgres:
                manifest['contents']='PostgreSQL 原生备份（已恢复校验）；'+('不含图片及视频，保留PDF。' if light else '含库内图片及已保存视频。')
            if postgres:manifest['contents']+=' 合同文件完整包含在数据库中；解密主密钥由服务器环境配置单独保管。'
            (stage / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
            filename = f"after-sales-{job['kind']}-{stamp:%Y%m%d-%H%M}-{job['id'][:8]}.tar.gz"
            archive = job['work'] / filename
            self._update(job, message='正在打包轻量备份…' if light else '正在打包完整备份…')
            with tarfile.open(archive, 'w:gz', compresslevel=1) as tar:
                for child in sorted(stage.iterdir()):
                    tar.add(child, arcname=child.name)
            checksum = digest(archive) + '  ' + filename + '\n'
            self._update(job, state='ready', message='备份已生成，可以保存', filename=filename,
                         folderName=('轻量' if light else '')+f'数据库备份{stamp.year}年{stamp.month}月{stamp.day}日{stamp:%H时%M分}',
                         createdAt=stamp.strftime('%Y-%m-%d %H:%M:%S'), size=archive.stat().st_size,
                         checksum=checksum, expires=time.time() + TTL)
        except Exception as error:
            logging.exception('%s data backup failed', job['kind'])
            message = str(error) if isinstance(error, ValueError) else '备份失败，请检查服务器剩余空间和文件权限后重试'
            shutil.rmtree(job['work'], ignore_errors=True)
            self._update(job, state='failed', message=message, expires=time.time() + TTL)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
            timer = threading.Timer(TTL + 1, self.cleanup)
            timer.daemon = True
            timer.start()

    def cleanup(self):
        with self.lock:
            self._cleanup()

    def _get(self, ident):
        self._cleanup()
        if not ID.fullmatch(ident) or ident not in self.jobs:
            raise ValueError('备份已过期/服务器已重启，请重新生成')
        return self.jobs[ident]

    def status(self, ident):
        with self.lock:
            return self._public(self._get(ident))

    def serve(self, handler, ident):
        with self.lock:
            job = self._get(ident)
            if job['state'] != 'ready':
                raise ValueError('备份尚未生成完成')
            stream = (job['work'] / job['filename']).open('rb')
            job['readers'] += 1
        try:
            handler.connection.settimeout(120)
            handler.send_response(200)
            handler.send_header('Content-Type', 'application/gzip')
            handler.send_header('Content-Length', str(job['size']))
            handler.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(job['filename']))
            handler.end_headers()
            with stream:
                shutil.copyfileobj(stream, handler.wfile, length=256 * 1024)
        except OSError:
            # Headers have already been sent: never append a JSON error to the archive.
            handler.close_connection = True
        finally:
            stream.close()
            with self.lock:
                job['readers'] -= 1
                self._cleanup()
