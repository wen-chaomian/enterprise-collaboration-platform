"""Native PostgreSQL snapshots and restore verification; never scrub live data."""
from contextlib import contextmanager
from pathlib import Path
import os
import secrets
import shutil
import subprocess
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def run(url, program, *args):
    parsed=make_url(url)
    directory=os.environ.get('PLATFORM_PG_BIN','')
    executable=str(Path(directory)/program) if directory else shutil.which(program)
    if not executable:
        local=Path('/Applications/Postgres.app/Contents/Versions/18/bin')/program
        executable=str(local) if local.exists() else None
    if not executable: raise ValueError('找不到 PostgreSQL 备份工具：'+program)
    env=os.environ.copy()
    for key in ('PGHOST','PGPORT','PGUSER','PGPASSWORD','PGDATABASE','PGSERVICE'):
        env.pop(key,None)
    env['PGDATABASE']=parsed.database
    for key,value in [('PGHOST',parsed.query.get('host',parsed.host)),('PGPORT',parsed.query.get('port',parsed.port)),('PGUSER',parsed.username),('PGPASSWORD',parsed.password)]:
        if value is not None:env[key]=str(value)
    result=subprocess.run([executable,*map(str,args)],env=env,capture_output=True,timeout=600)
    if result.returncode:raise RuntimeError(program+' failed: '+result.stderr.decode(errors='replace')[-1500:])
    return result.stdout


@contextmanager
def temporary_database(url):
    parsed=make_url(url);name='platform_restore_'+secrets.token_hex(12)
    admin=create_engine(parsed.set(database='postgres'),isolation_level='AUTOCOMMIT')
    try:
        with admin.connect() as c:c.exec_driver_sql('CREATE DATABASE '+name)
        yield parsed.set(database=name).render_as_string(hide_password=False)
    finally:
        with admin.connect() as c:c.exec_driver_sql('DROP DATABASE IF EXISTS '+name+' WITH (FORCE)')
        admin.dispose()


def counts(conn):
    names=conn.exec_driver_sql("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename").scalars()
    return {n:conn.exec_driver_sql('SELECT count(*) FROM "'+n.replace('"','""')+'"').scalar() for n in names}


def strip_media(conn):
    from modules.admin.data_backups import without_media
    names=list(counts(conn))
    for name in names:
        table='"'+name.replace('"','""')+'"'
        conn.exec_driver_sql('ALTER TABLE '+table+' DISABLE TRIGGER USER')
        if name in ('order_videos','deleted_video_cleanup'):
            conn.exec_driver_sql('DELETE FROM '+table)
        else:
            rows=conn.exec_driver_sql('SELECT ctid::text AS _physical_row,* FROM '+table).mappings().all()
            for row in rows:
                changes={}
                for col,value in row.items():
                    if col=='_physical_row' or not isinstance(value,str):continue
                    clean='[]' if col in ('videos','fault_videos','deduction_videos') else without_media(value)
                    if clean is None:clean=''
                    if clean!=value:changes[col]=clean
                if changes:
                    assignments=','.join('"'+col+'"=:'+str(i) for i,col in enumerate(changes))
                    conn.execute(text('UPDATE '+table+' SET '+assignments+' WHERE ctid=CAST(:row AS tid)'),{**{str(i):v for i,v in enumerate(changes.values())},'row':row['_physical_row']})
        conn.exec_driver_sql('ALTER TABLE '+table+' ENABLE TRIGGER USER')


def snapshot(app,stage,light):
    from modules.admin.data_backups import ID
    from shared import order_videos
    url=app.DATABASE_URL;dump=stage/'database.dump'
    # The same lock as BEGIN IMMEDIATE protects immutable media deletion and
    # makes pg_dump and attachment pinning describe one business state.
    with app.db() as guard:
        guard.execute('BEGIN IMMEDIATE');stamp=app.beijing_now()
        expected=counts(guard.connection)
        run(url,'pg_dump','--format=custom','--no-owner','--no-acl','--file',dump)
        if not light:
            folder=order_videos.root(app);videos=stage/'videos';videos.mkdir()
            registered=dict((r['id'],r['size']) for r in guard.execute('SELECT id,size FROM order_videos'))
            paths={p.name:p for p in folder.iterdir() if ID.fullmatch(p.name)} if folder.exists() else {}
            if set(registered)-set(paths):raise ValueError('有视频文件缺失，无法生成完整备份')
            for ident,path in paths.items():
                if path.is_symlink() or not path.is_file() or (ident in registered and path.stat().st_size!=registered[ident]):
                    raise ValueError('视频文件异常，无法生成完整备份')
                try:os.link(path,videos/ident)
                except OSError:shutil.copyfile(path,videos/ident)
    # Actually restore every backup into a disposable database before publishing.
    with temporary_database(url) as restore_url:
        run(restore_url,'pg_restore','--exit-on-error','--no-owner','--no-acl','--dbname',make_url(restore_url).database,dump)
        engine=create_engine(restore_url)
        try:
            with engine.begin() as conn:
                if counts(conn)!=expected:raise ValueError('备份恢复后的记录数量不一致')
                if light:strip_media(conn)
                result=counts(conn)
            if light:
                run(restore_url,'pg_dump','--format=custom','--no-owner','--no-acl','--file',dump)
        finally:engine.dispose()
    return stamp,result
