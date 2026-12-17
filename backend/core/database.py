"""SQLite connection lifecycle; schema and business transactions remain unchanged."""
import sqlite3
from core import tracking_numbers

def connect(path, events):
    class PlatformConnection(sqlite3.Connection):
        def execute(self,sql,*args):
            from core.change_bus import table
            result=super().execute(sql,*args)
            name=table(sql)
            if name:self.changed_tables.add(name)
            return result
        def executemany(self,sql,*args):
            from core.change_bus import table
            result=super().executemany(sql,*args)
            name=table(sql)
            if name:self.changed_tables.add(name)
            return result
        def commit(self):
            super().commit()
            from core.change_bus import committed
            committed(str(path.resolve()),self.changed_tables)
            self.changed_tables.clear()
        def rollback(self):
            super().rollback();self.changed_tables.clear()
        def __exit__(self, *args):
            changed = self.total_changes > 0
            try:
                result = super().__exit__(*args)
                if args[0] is None and changed:
                    with events: events.notify_all()
                    from core.change_bus import committed
                    committed(str(path.resolve()),self.changed_tables)
                return result
            finally:
                self.close()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5, factory=PlatformConnection)
    conn.changed_tables=set()
    conn.row_factory = sqlite3.Row
    conn.create_function('TRACKING_KEY', 1, tracking_numbers.key, deterministic=True)
    conn.create_function('ACCOUNT_KEY', 1, lambda value: str(value or '').strip().casefold(), deterministic=True)
    conn.execute('PRAGMA busy_timeout=5000')
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


def table_info(conn, table):
    if not table.replace('_','').isalnum(): raise ValueError('Invalid table name')
    if getattr(conn,'dialect','sqlite')=='postgresql':
        return conn.execute("SELECT ordinal_position-1 AS cid,column_name AS name,data_type AS type FROM information_schema.columns WHERE table_schema='public' AND table_name=? ORDER BY ordinal_position",(table,)).fetchall()
    return conn.execute('PRAGMA table_info('+table+')').fetchall()
