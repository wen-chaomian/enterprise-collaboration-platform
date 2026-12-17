"""Transactional cache stamps. Each table has its own row, never a global write lock.
Stamps also change for direct SQL writes; rollbacks leave the visible stamp unchanged.
"""
import re


def initialize_sqlite(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS cache_revisions(table_name TEXT PRIMARY KEY, revision TEXT NOT NULL)')
    names=[r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    for name in names:
        if name == 'cache_revisions' or not re.fullmatch(r'[a-zA-Z_][a-zA-Z_0-9]*',name): continue
        conn.execute('INSERT OR IGNORE INTO cache_revisions VALUES(?,lower(hex(randomblob(16))))',(name,))
        for event in ('INSERT','UPDATE','DELETE'):
            conn.execute(f'''CREATE TRIGGER IF NOT EXISTS cache_stamp_{name}_{event.lower()}
            AFTER {event} ON "{name}" BEGIN
            UPDATE cache_revisions SET revision=lower(hex(randomblob(16))) WHERE table_name='{name}'; END''')
