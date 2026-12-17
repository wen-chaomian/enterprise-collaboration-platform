"""Copy a consistent SQLite snapshot into an EMPTY PostgreSQL database and verify every row.
Does not change the source database or application's connection configuration.
"""
import argparse,hashlib,json,sqlite3,tempfile
from pathlib import Path
from sqlalchemy import create_engine,MetaData,select,text
from alembic.config import Config
from alembic import command


def fingerprint(rows):
    # Keep the original canonical hash, but sort large image-bearing rows on
    # disk instead of retaining the table and its joined serialization in RAM.
    with tempfile.TemporaryDirectory(prefix='platform-row-hash-') as folder:
        with sqlite3.connect(str(Path(folder)/'rows.db')) as scratch:
            scratch.execute('PRAGMA temp_store=FILE')
            scratch.execute('PRAGMA cache_size=-2048')
            scratch.execute('CREATE TABLE serialized(value TEXT NOT NULL)')
            for row in rows:
                value=json.dumps(dict(row),ensure_ascii=False,sort_keys=True,separators=(',',':'))
                scratch.execute('INSERT INTO serialized VALUES (?)',(value,))
            scratch.commit()
            digest=hashlib.sha256()
            separator=b''
            for (value,) in scratch.execute('SELECT value FROM serialized ORDER BY value COLLATE BINARY'):
                digest.update(separator)
                digest.update(value.encode())
                separator=b'\n'
            return digest.hexdigest()


def migrate(source,url,report_path):
    if not source.is_file(): raise ValueError('Source database does not exist')
    engine=create_engine(url)
    with engine.connect() as c:
        if c.execute(text("SELECT 1 FROM information_schema.tables WHERE table_schema='public' LIMIT 1")).first():
            raise ValueError('Target must be an empty database; refusing to overwrite')
    with tempfile.TemporaryDirectory(prefix='platform-sqlite-snapshot-') as folder:
        snapshot=Path(folder)/'source.db'
        with sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True) as original:
            with sqlite3.connect(snapshot) as target: original.backup(target)
        c=sqlite3.connect(snapshot);c.row_factory=sqlite3.Row
        c.create_function('ACCOUNT_KEY',1,lambda s:str(s or '').strip().casefold(),deterministic=True)
        from core.tracking_numbers import key
        c.create_function('TRACKING_KEY',1,key,deterministic=True)
        if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('Invalid SQLite source')
        config=Config();config.set_main_option('script_location',str(Path(__file__).resolve().parents[1]/'migrations'))
        config.set_main_option('sqlalchemy.url',url.replace('%','%%'))
        # Schema and data are committed together, or rolled back together.
        with engine.begin() as pg:
            config.attributes['connection']=pg
            command.upgrade(config,'20261104_01')
            if 'service_message_seen' in {row['name'] for row in c.execute('PRAGMA table_info(order_update_counts)')}:
                pg.execute(text('ALTER TABLE order_update_counts ADD COLUMN service_message_seen INTEGER NOT NULL DEFAULT 0'))
            supplier_columns={row['name'] for row in c.execute('PRAGMA table_info(payment_suppliers)')}
            for column in ('supplier_type','deleted_at'):
                if column in supplier_columns:
                    pg.execute(text(f"ALTER TABLE payment_suppliers ADD COLUMN {column} TEXT NOT NULL DEFAULT ''"))
            import runpy
            contract_schema=runpy.run_path(str(Path(__file__).resolve().parents[1]/'migrations/versions/20261113_06_contracts.py'))['SQL']
            for statement in contract_schema.split(';'):
                if statement.strip(): pg.execute(text(statement))
            job_columns={row['name'] for row in c.execute('PRAGMA table_info(contract_jobs)')}
            if 'workflow_version' in job_columns:
                pg.execute(text("ALTER TABLE contract_jobs ADD COLUMN IF NOT EXISTS workflow_version INTEGER NOT NULL DEFAULT 0"))
                pg.execute(text("ALTER TABLE contract_jobs ADD COLUMN IF NOT EXISTS approval TEXT NOT NULL DEFAULT ''"))
            from modules.contracts.storage import metadata as contract_metadata
            contract_metadata.create_all(pg.execution_options(schema_translate_map={'contract_private':None}))
            user_columns={row['name'] for row in c.execute('PRAGMA table_info(users)')}
            current_permissions='knowledge_enabled' in user_columns
            if current_permissions:
                pg.execute(text('ALTER TABLE users ADD COLUMN knowledge_enabled INTEGER NOT NULL DEFAULT 0'))
            if 'order_date' in {row['name'] for row in c.execute('PRAGMA table_info(payment_requests)')}:
                pg.execute(text("ALTER TABLE payment_requests ADD COLUMN order_date TEXT NOT NULL DEFAULT ''"))
            if 'tax_modules' in user_columns:
                pg.execute(text('ALTER TABLE users ADD COLUMN IF NOT EXISTS tax_modules TEXT'))
            from modules.accounts.device_login import TABLE_SQL
            pg.execute(text(TABLE_SQL))
            metadata=MetaData();metadata.reflect(pg)
            names=[r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name!='cache_revisions'")]
            # Preserve the optional local-only fixture ledger; it is not a business module.
            if 'local_demo_seeds' in names:
                pg.execute(text('CREATE TABLE local_demo_seeds(seed_key TEXT PRIMARY KEY,record_id TEXT NOT NULL)'))
                metadata.reflect(pg,only=['local_demo_seeds'],extend_existing=True)
            unknown=set(names)-set(metadata.tables)
            if unknown: raise ValueError('Unmapped source tables: '+str(unknown))
            report={'source':str(source),'database':'PostgreSQL','tables':{},'verified':False}
            for name in names:
                source_query='SELECT * FROM "'+name.replace('"','""')+'" ORDER BY rowid'
                table=metadata.tables[name]
                source_columns={row['name'] for row in c.execute('PRAGMA table_info("'+name.replace('"','""')+'")')}
                missing=source_columns-set(table.columns.keys())
                if missing: raise ValueError(f'Unmapped columns {name}: {missing}')
                cursor=c.execute(source_query)
                count=0
                while batch:=cursor.fetchmany(10):
                    pg.execute(table.insert(),[dict(row) for row in batch])
                    count+=len(batch)
                before_hash=fingerprint(c.execute(source_query))
                after_count=0
                def restored_rows():
                    nonlocal after_count
                    with pg.execute(select(table).execution_options(yield_per=1)) as result:
                        for row in result.mappings():
                            after_count+=1
                            yield {k:v for k,v in row.items() if k in source_columns}
                after_hash=fingerprint(restored_rows())
                if count!=after_count or before_hash!=after_hash: raise ValueError('Data mismatch in '+name)
                report['tables'][name]={'count':count,'sha256':before_hash,'match':True}
                print(json.dumps({'table':name,'rows':count,'verified':True}),flush=True)
            # Recent snapshots already contain explicit grants made after the historical resets.
            if current_permissions:
                pg.execute(text('CREATE TEMP TABLE imported_grants ON COMMIT DROP AS SELECT id,service_modules,repair_modules,research_modules,job_guide_enabled,job_guide_edit FROM users'))
            command.upgrade(config,'head')
            if current_permissions:
                pg.execute(text('''UPDATE users u SET service_modules=g.service_modules,repair_modules=g.repair_modules,
                    research_modules=g.research_modules,job_guide_enabled=g.job_guide_enabled,job_guide_edit=g.job_guide_edit
                    FROM imported_grants g WHERE g.id=u.id AND
                    (u.service_modules,u.repair_modules,u.research_modules,u.job_guide_enabled,u.job_guide_edit)
                    IS DISTINCT FROM (g.service_modules,g.repair_modules,g.research_modules,g.job_guide_enabled,g.job_guide_edit)'''))
            report['verified']=True
        c.close()
    engine.dispose()
    report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(json.dumps({'verified':True,'tables':len(report['tables']),'rows':sum(t['count'] for t in report['tables'].values()),'report':str(report_path)},ensure_ascii=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--url',required=True);p.add_argument('--report',type=Path,required=True)
    a=p.parse_args();migrate(a.source,a.url,a.report)
