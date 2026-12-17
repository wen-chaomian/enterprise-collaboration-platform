"""Small, permission-scoped version checks shared by polling and SSE."""
from core.read_cache import digest,projection
from core import concurrency

TABLES={
 'repair':('orders','repair_units','repair_customer_entries','order_message_reads','order_update_counts'),
 'billing':('orders','company_entities'),
 'offline':('offline_orders','offline_customers','company_entities','customer_sources','product_brands'),
 'returns':('return_orders','repair_units'),
 'payments':('payment_requests','refunds','payment_suppliers','supplier_accounts','company_entities'),
 'units':('payment_suppliers','supplier_accounts','company_entities'),
 'repair_orders':('orders','repair_units','company_entities'),
 'return_orders':('return_orders','repair_units'),
 'offline_orders':('offline_orders','offline_customers','company_entities'),
 'customers':('orders','repair_customer_entries'),
 'statistics':('orders','offline_orders','return_orders'),
 'tasks':('finance_tasks','finance_task_options'),
 'weekly':('finance_weekly',), 'purchase_weekly':('purchase_weekly',),
 'issues':('purchase_records','purchase_record_suppliers'),
 'changes':('purchase_records','purchase_record_suppliers'),
 'supplier_changes':('work_records','work_record_options'),
 'production':('work_records','work_record_options'),
 'projects':('research_projects','research_project_progress','research_project_owners'),
 'knowledge-library':('shared_knowledge','knowledge_categories'),
 'job-guides':('job_guide_rows','job_guide_contacts','job_guide_versions'),
 'memos':('workspace_notes',), 'logs':('update_logs','update_log_reads'),
 'admin':('*',),
}

def dependencies(scope):
    if scope not in TABLES:raise ValueError('刷新模块无效')
    return (*TABLES[scope],'users','system_settings')

def authorize(user,scope):
    from modules.repair import service_modules,repair_modules
    from modules.work import finance_tasks
    role=user['role'];data=dict(user)
    if scope not in TABLES:raise ValueError('刷新模块无效')
    if scope=='knowledge-library':
        from modules.knowledge.knowledge_library import require_access
        return require_access(user)
    if role=='admin':return
    common={'knowledge-library','job-guides','memos','logs'}
    permitted={
      'service':{'repair','billing','offline','returns','customers','statistics'},
      'repair':{'repair','returns','production'},'supplier':{'repair','returns'},
      'finance':{'payments','units','repair_orders','return_orders','offline_orders','tasks','weekly'},
      'cashier':{'payments'},'purchase':{'payments','units','issues','changes','supplier_changes','purchase_weekly'},
      'research':{'production','projects'},'tax':{'weekly','repair_orders','offline_orders'},
      'boss':{'repair_orders','return_orders','offline_orders'},
    }.get(role,set())
    if scope not in permitted|common:raise PermissionError('无权查看此模块变化')
    if scope in common:
        if scope=='job-guides' and (role in ('supplier','boss') or not data.get('job_guide_enabled')):raise PermissionError('未分配岗位工作指引')
        if scope=='memos' and role not in ('service','finance','cashier','purchase','research','tax'):raise PermissionError('无权查看备忘录')
        if scope=='logs' and role in ('repair','supplier'):raise PermissionError('无权查看此模块')
        return
    if role=='service':service_modules.require(user,('repair' if scope=='customers' else scope,))
    if role in ('repair','supplier'):repair_modules.require(user,scope)
    if role=='finance' or (role=='tax' and scope in ('repair_orders','offline_orders')):finance_tasks.require(user,scope)
    if role=='research':
        from modules.research.research_workspace import assigned
        if scope not in assigned(user):raise PermissionError('未分配此模块')

def revision(core,conn,user,scope,known=None):
    user=conn.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone()
    if not user or not user['enabled'] or not user['approved']:raise PermissionError('账号不可用')
    authorize(user,scope)
    tables=dependencies(scope)
    if '*' in tables:rows=conn.execute('SELECT table_name,revision FROM cache_revisions ORDER BY table_name').fetchall()
    else:rows=conn.execute('SELECT table_name,revision FROM cache_revisions WHERE table_name IN ('+','.join('?' for _ in tables)+') ORDER BY table_name',tables).fetchall()
    values=[(r['table_name'],r['revision']) for r in rows]
    generations=dict(values)
    if known is not None:known.update(generations)
    database=getattr(core,'DATABASE_URL','') or str(core.DB_PATH)
    role=user['role']
    # Fast per-account/per-unit counters avoid unrelated order updates.
    if scope in ('repair','statistics','repair_orders','offline_orders','weekly','purchase_weekly'):
        values.append(('business-day',core.beijing_now().date().isoformat()))
    if scope=='repair':
        values=[v for v in values if v[0]!='order_message_reads']
        values.append(('own-reads',concurrency.counter(conn,'message-read:'+str(user['id']))))
    if role=='service' and scope=='offline':
        values=[v for v in values if v[0] not in ('offline_orders','offline_customers')]
        values.append(('own-offline',concurrency.counter(conn,'offline:'+str(user['id']))))
    if role in ('repair','supplier') and scope=='repair':
        values=[v for v in values if v[0] not in ('orders','repair_customer_entries')]
        values.append(('own-unit',concurrency.counter(conn,'unit:'+str(user['supplier_id']))))
    if role in ('repair','supplier') and scope=='returns':
        values=[v for v in values if v[0]!='return_orders']
        unit=user['supplier_id']
        subset=projection(database,generations.get('return_orders'),
                          'unit-return-version',unit,60,lambda:digest([tuple(r) for r in conn.execute(
                              'SELECT id,row_revision FROM return_orders WHERE supplier_id=? ORDER BY id',(unit,))]))
        values.append(('unit-returns',subset))
    if scope=='payments' and role in ('cashier','purchase'):
        from modules.payments.payment_workflow import sync_revision
        subset=projection(database,values,'visible-payment-version',
                          [role,user['id']],60,lambda:sync_revision(conn,user))
        values=[v for v in values if v[0] in ('refunds','users','system_settings')]+[('payments',subset)]
    if scope=='memos':
        values=[v for v in values if v[0]!='workspace_notes']
        subset=projection(database,generations.get('workspace_notes'),
                          'own-note-version',user['id'],120,lambda:digest([tuple(r) for r in conn.execute(
                              'SELECT id,version FROM workspace_notes WHERE owner=? ORDER BY id',(user['id'],))]))
        values.append(('own-notes',subset))
    return digest([scope,dict(user),values])
