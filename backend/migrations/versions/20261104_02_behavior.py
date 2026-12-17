"""Revision counters, normalization, JSON projections and persistent unit numbering."""
import json
from pathlib import Path
from alembic import op
revision='20261104_02'
down_revision='20261104_01'
branch_labels=None
depends_on=None

def upgrade():
    sql=(Path(__file__).parents[1]/'postgres_functions.sql').read_text()
    op.get_bind().exec_driver_sql(sql)
    schema=json.loads((Path(__file__).parents[1]/'sqlite_baseline.json').read_text())
    for table in ('orders','offline_orders','offline_customers','payment_requests','refunds','payment_suppliers','supplier_accounts','company_entities'):
        columns=[c['name'] for c in schema[table]['columns'] if c['name'] not in ('row_revision','repair_seen_revision')]
        changed=' OR '.join(f'OLD.{c} IS DISTINCT FROM NEW.{c}' for c in columns)
        op.execute(f'''CREATE FUNCTION revision_{table}() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN IF {changed} THEN NEW.row_revision:=OLD.row_revision+1; END IF; RETURN NEW; END $$''')
        op.execute(f'CREATE TRIGGER revision_{table} BEFORE UPDATE ON {table} FOR EACH ROW EXECUTE FUNCTION revision_{table}()')
    for table in ('orders','offline_orders','offline_customers','payment_requests','refunds'):
        for event,refs in [('INSERT',('NEW',)),('DELETE',('OLD',)),('UPDATE',('OLD','NEW'))]:
            statements=[]
            for ref in refs:
                scopes=["'orders'",f"'unit:' || COALESCE({ref}.supplier_id,'')"] if table=='orders' else ([f"'offline:' || COALESCE({ref}.owner_user_id::text,'')"] if table.startswith('offline_') else [])
                for scope in scopes+[f"'table:{table}'"]:
                    statements.append(f'INSERT INTO sync_counters(scope,revision) VALUES({scope},1) ON CONFLICT(scope) DO UPDATE SET revision=sync_counters.revision+1;')
            condition='OLD.row_revision IS DISTINCT FROM NEW.row_revision'+(' OR OLD.repair_seen_revision IS DISTINCT FROM NEW.repair_seen_revision' if table=='orders' else '')
            body=''.join(statements)
            if event=='UPDATE':body='IF '+condition+' THEN '+body+' END IF;'
            name=f'sync_{table}_{event.lower()}'
            op.execute(f'CREATE FUNCTION {name}() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN {body} RETURN NULL; END $$')
            op.execute(f'CREATE TRIGGER {name} AFTER {event} ON {table} FOR EACH ROW EXECUTE FUNCTION {name}()')
    for table in ('payment_suppliers','company_entities'):
        op.execute(f'''CREATE FUNCTION number_{table}() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE n bigint;
        BEGIN
          PERFORM pg_advisory_xact_lock(hashtextextended('{table}_number',0));
          SELECT COALESCE(MAX(number),0)+1 INTO n FROM payment_unit_numbers WHERE kind='{table}';
          INSERT INTO payment_unit_numbers(kind,unit_id,number) VALUES('{table}',NEW.id,n);
          UPDATE {table} SET unit_code='G'||lpad(n::text,GREATEST(3,length(n::text)),'0') WHERE id=NEW.id;
          RETURN NULL;
        END $$''')
        op.execute(f'CREATE TRIGGER {table}_number AFTER INSERT ON {table} FOR EACH ROW EXECUTE FUNCTION number_{table}()')
    op.execute('''CREATE FUNCTION cleanup_order_reads() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN DELETE FROM order_update_counts WHERE order_id=OLD.id;
    DELETE FROM order_message_reads WHERE order_id=OLD.id; RETURN NULL; END $$''')
    op.execute('CREATE TRIGGER cleanup_order_reads AFTER DELETE ON orders FOR EACH ROW EXECUTE FUNCTION cleanup_order_reads()')
    for table,info in schema.items():
        for fk in info['foreign_keys']:
            op.create_foreign_key('fk_'+table+'_'+fk['from'],table,fk['table'],[fk['from']],[fk['to']],ondelete=fk['on_delete'])

def downgrade():
    raise RuntimeError('Restore a verified backup instead of destructive downgrade')
