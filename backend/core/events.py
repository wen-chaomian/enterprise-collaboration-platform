"""Business implementation with explicit application dependencies."""

def order_sync_revision(services, conn, user):
    if user['role'] == 'boss':
        revisions = [(row['table_name'], row['revision']) for row in conn.execute(
            "SELECT table_name, revision FROM cache_revisions WHERE table_name IN ('orders','return_orders','offline_orders','offline_customers','company_entities') ORDER BY table_name")]
        return services.hashlib.sha256(services.json.dumps(revisions).encode()).hexdigest()
    if user['role'] in ('finance', 'cashier', 'purchase'):
        return services.payment_workflow.sync_revision(conn, user)
    scope = 'unit:' + str(user['supplier_id']) if user['role'] in ('repair', 'supplier') else 'orders'
    value = [user['role'], user['supplier_id'], services.master.revision(conn), services.concurrency.counter(conn, scope), services.concurrency.message_read_revision(conn,user), services.concurrency.counter(conn, 'offline:' + str(user['id'])) if user['role'] in ('service', 'admin') else 0]
    return services.hashlib.sha256(services.json.dumps(value).encode()).hexdigest()
