"""PostgreSQL connection boundary for existing domain repositories.
SQLAlchemy owns bounded pools; transactions commit before synchronization wakes.
No schema creation or data migration occurs on a normal application connection.
"""
import re
import sqlite3
from functools import lru_cache
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError, OperationalError, DBAPIError

@lru_cache(maxsize=8)
def engine(url):
    return create_engine(url,pool_size=10,max_overflow=15,pool_timeout=15,pool_pre_ping=True,connect_args={'prepare_threshold':None},isolation_level='AUTOCOMMIT')

class Row:
    def __init__(self,keys,values): self._keys=tuple(keys);self._values=tuple(values)
    def keys(self): return self._keys
    def __getitem__(self,key): return self._values[key] if isinstance(key,int) else self._values[self._keys.index(key)]
    def __iter__(self): return iter(self._values)
    def __len__(self): return len(self._values)

class Result:
    def __init__(self,result):
        self.rowcount=result.rowcount;self.lastrowid=None
        keys=tuple(result.keys()) if result.returns_rows else ()
        visible=[i for i,k in enumerate(keys) if k!='_insertion_order']
        self._keys=tuple(keys[i] for i in visible)
        self._rows=iter(tuple(row[i] for i in visible) for row in (result.fetchall() if result.returns_rows else ()))
        result.close()
    def fetchone(self):
        value=next(self._rows,None)
        return Row(self._keys,value) if value is not None else None
    def fetchall(self): return [Row(self._keys,r) for r in self._rows]
    def __iter__(self):
        while (row:=self.fetchone()) is not None: yield row

# Translate SQL parameter syntax and case-insensitive LIKE outside quoted literals.
def parameters(sql):
    pieces=re.split(r"('(?:''|[^'])*'|\"(?:\"\"|[^\"])*\")",sql)
    return ''.join(p.replace('%','%%') if i%2 else re.sub(r'\bLIKE\b','ILIKE',p,flags=re.I).replace('%','%%').replace('?','%s') for i,p in enumerate(pieces))

class Connection:
    dialect='postgresql'
    def __init__(self,url,events):
        self.connection=engine(url).connect();self.events=events;self.in_transaction=False;self.total_changes=0;self.closed=False;self.url=url;self.changed_tables=set()
    def begin(self, immediate=False):
        if not self.in_transaction:
            # A read snapshot keeps counts/pages/export batches consistent without
            # joining the global writer queue. All audited BEGIN callers are reads.
            mode = 'READ COMMITTED' if immediate else 'REPEATABLE READ READ ONLY'
            self.connection.exec_driver_sql('BEGIN ISOLATION LEVEL '+mode)
            self.in_transaction=True
            if immediate:
                # Preserve existing read/validate/write atomicity until domain
                # writers are explicitly migrated to narrower locks.
                self.connection.exec_driver_sql('SELECT pg_advisory_xact_lock(7420191104)')
    def execute(self,sql,args=()):
        sql=sql.replace('!=-', '!= -')
        sql=re.sub(r'\browid\b','_insertion_order',sql)
        sql=sql.replace("datetime('now','-60 days','+8 hours')","to_char((CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai') - INTERVAL '60 days','YYYY-MM-DD HH24:MI:SS')")
        command=sql.strip().split(None,1)[0].upper()
        if sql.strip().upper() in ('BEGIN IMMEDIATE','BEGIN'):
            self.begin(immediate=sql.strip().upper() == 'BEGIN IMMEDIATE');return None
        if command in ('INSERT','UPDATE','DELETE') and not self.in_transaction:self.begin(immediate=True)
        savepoint=command in ('INSERT','UPDATE','DELETE')
        if savepoint:self.connection.exec_driver_sql('SAVEPOINT statement_write')
        try:
            result=Result(self.connection.exec_driver_sql(parameters(sql),tuple(args)))
            if savepoint:
                self.connection.exec_driver_sql('RELEASE SAVEPOINT statement_write')
                self.total_changes+=max(0,result.rowcount)
                from core.change_bus import table
                name=table(sql)
                if name and result.rowcount:self.changed_tables.add(name)
            return result
        except IntegrityError as e:
            if savepoint:self.connection.exec_driver_sql('ROLLBACK TO SAVEPOINT statement_write')
            raise sqlite3.IntegrityError(str(e.orig)) from e
        except OperationalError as e:
            raise sqlite3.OperationalError('busy: concurrent transaction; retry' if getattr(e.orig,'sqlstate','') in ('40001','40P01','55P03') else str(e.orig)) from e
    def executemany(self,sql,rows):
        for row in rows:self.execute(sql,row)
    def commit(self):
        if self.in_transaction:
            try:
                self.connection.exec_driver_sql('COMMIT')
                from core.change_bus import committed
                committed(self.url,self.changed_tables)
                self.changed_tables.clear()
            except OperationalError as e:
                raise sqlite3.OperationalError('busy: concurrent transaction; retry') from e
            finally:self.in_transaction=False
    def rollback(self):
        if self.in_transaction:self.connection.exec_driver_sql('ROLLBACK');self.in_transaction=False
        self.changed_tables.clear()
    def close(self):
        if not self.closed:
            self.rollback();self.connection.close();self.closed=True
    def __enter__(self):return self
    def __exit__(self,typ,value,tb):
        try:
            if typ is None:
                self.commit()
                if self.total_changes:
                    with self.events:self.events.notify_all()
            else:self.rollback()
        finally:self.close()

def check_schema(url):
    from pathlib import Path
    from alembic.script import ScriptDirectory
    expected=set(ScriptDirectory(str(Path(__file__).resolve().parents[1]/'migrations')).get_heads())
    with engine(url).connect() as c:
        if c.exec_driver_sql("SELECT to_regclass('alembic_version')").scalar_one() is None:
            from core.bootstrap import upgrade_database
            upgrade_database(url, fresh_only=True)
        actual=set(c.exec_driver_sql('SELECT version_num FROM alembic_version').scalars())
        if actual!=expected:
            raise RuntimeError('PostgreSQL schema is not current; run database migration first'
                               f' (current: {sorted(actual)}, expected: {sorted(expected)})')
