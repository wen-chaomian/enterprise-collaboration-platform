"""Repair unit categories and historical order workflow snapshots."""
KINDS = ('internal', 'supplier', 'other')


def order_kind(row):
    value = row['repair_unit_kind'] if 'repair_unit_kind' in row.keys() else ''
    if value in KINDS: return value
    if row['supplier_id'] == 'OTHER': return 'other'
    return 'internal' if row['repair_mode'] == 'internal' else 'supplier'


def initialize(conn):
    if 'repair_unit_kind' not in {r['name'] for r in conn.execute('PRAGMA table_info(orders)')}:
        conn.execute("ALTER TABLE orders ADD COLUMN repair_unit_kind TEXT NOT NULL DEFAULT ''")
        conn.execute("UPDATE orders SET repair_unit_kind=CASE WHEN supplier_id='OTHER' THEN 'other' WHEN repair_mode='internal' THEN 'internal' ELSE 'supplier' END")
