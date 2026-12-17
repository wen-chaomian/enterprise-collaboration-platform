"""Database initialization/migrations; invoked once at startup."""
def init_db(services):
    with services.db() as conn:
        conn.execute('PRAGMA journal_mode=WAL')
        fresh = not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' LIMIT 1").fetchone()
        conn.execute("CREATE TABLE IF NOT EXISTS order_text_labels(kind TEXT NOT NULL, order_id TEXT NOT NULL, text TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(kind,order_id))")
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL, account TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, salt TEXT NOT NULL, role TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 1, enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS remembered_logins(token_hash TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,password_version TEXT NOT NULL,expires_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS system_settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, tracking_no TEXT UNIQUE NOT NULL, order_no TEXT DEFAULT '', customer TEXT DEFAULT '', phone TEXT DEFAULT '', product TEXT NOT NULL, reason TEXT DEFAULT '', note TEXT DEFAULT '', owner_service TEXT DEFAULT '', source TEXT NOT NULL, status INTEGER NOT NULL, human_damage INTEGER, damage_fee TEXT DEFAULT '', damage_note TEXT DEFAULT '', diagnosis TEXT DEFAULT '', result TEXT DEFAULT '', payment_confirmed INTEGER DEFAULT 0, erp_order_no TEXT DEFAULT '', return_tracking_no TEXT DEFAULT '', images TEXT DEFAULT '[]', logs TEXT DEFAULT '[]', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS refunds(id TEXT PRIMARY KEY, refund_type TEXT NOT NULL, amount TEXT NOT NULL, reason TEXT DEFAULT '', payee_info TEXT DEFAULT '', tracking_no TEXT DEFAULT '', proof_images TEXT DEFAULT '[]', status TEXT NOT NULL DEFAULT 'pending', created_by TEXT NOT NULL, created_name TEXT NOT NULL, finance_note TEXT DEFAULT '', processed_by TEXT DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS payment_suppliers(id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, location TEXT DEFAULT '', contact TEXT DEFAULT '', phone TEXT DEFAULT '', tax_type TEXT DEFAULT '', invoice_type TEXT DEFAULT '', invoice_markup TEXT DEFAULT '', settlement_method TEXT DEFAULT '', notes TEXT DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS supplier_accounts(id TEXT PRIMARY KEY, supplier_id TEXT NOT NULL, account_name TEXT NOT NULL, bank_name TEXT DEFAULT '', bank_branch TEXT DEFAULT '', account_no TEXT NOT NULL, is_default INTEGER NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS company_entities(id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, short_name TEXT DEFAULT '', tax_no TEXT DEFAULT '', bank_name TEXT DEFAULT '', bank_account TEXT DEFAULT '', address_phone TEXT DEFAULT '', notes TEXT DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS payment_requests(id TEXT PRIMARY KEY, request_no TEXT UNIQUE NOT NULL, request_type TEXT NOT NULL, amount REAL NOT NULL, purpose TEXT NOT NULL, payee_name TEXT NOT NULL, payee_account_info TEXT DEFAULT '', supplier_id TEXT DEFAULT '', supplier_account_id TEXT DEFAULT '', company_entity_id TEXT DEFAULT '', expected_date TEXT DEFAULT '', invoice_required INTEGER NOT NULL DEFAULT 1, invoice_status TEXT NOT NULL DEFAULT 'unmarked', invoice_type TEXT DEFAULT '', invoice_no TEXT DEFAULT '', invoice_amount REAL NOT NULL DEFAULT 0, invoice_date TEXT DEFAULT '', attachments TEXT DEFAULT '[]', payment_proof TEXT DEFAULT '[]', status TEXT NOT NULL DEFAULT 'pending', applicant_account TEXT NOT NULL, applicant_name TEXT NOT NULL, applicant_role TEXT NOT NULL, finance_account TEXT DEFAULT '', finance_name TEXT DEFAULT '', finance_note TEXT DEFAULT '', reviewed_at TEXT DEFAULT '', cashier_account TEXT DEFAULT '', cashier_name TEXT DEFAULT '', cashier_note TEXT DEFAULT '', paid_at TEXT DEFAULT '', payment_reference TEXT DEFAULT '', logs TEXT DEFAULT '[]', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS offline_customers(id TEXT PRIMARY KEY, owner_account TEXT NOT NULL, owner_name TEXT NOT NULL, company_name TEXT NOT NULL, contact_info TEXT DEFAULT '', source_channel TEXT DEFAULT '', contact_channel TEXT DEFAULT '', notes TEXT DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS offline_orders(id TEXT PRIMARY KEY, local_order_no TEXT UNIQUE NOT NULL, erp_order_no TEXT DEFAULT '', customer_id TEXT NOT NULL, owner_account TEXT NOT NULL, owner_name TEXT NOT NULL, business_company_id TEXT DEFAULT '', collection_company_id TEXT DEFAULT '', customer_payment_method TEXT DEFAULT '', collection_method TEXT DEFAULT '', contact_snapshot TEXT DEFAULT '', products TEXT NOT NULL DEFAULT '[]', total_amount REAL NOT NULL DEFAULT 0, invoice_required INTEGER NOT NULL DEFAULT 1, invoice_status TEXT NOT NULL DEFAULT 'pending', invoice_type TEXT DEFAULT '', invoice_title TEXT DEFAULT '', invoice_no TEXT DEFAULT '', order_date TEXT DEFAULT '', contract_date TEXT DEFAULT '', payment_date TEXT DEFAULT '', delivery_date TEXT DEFAULT '', notes TEXT DEFAULT '', timeline TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_payment_requests_status_created ON payment_requests(status, created_at);
        CREATE INDEX IF NOT EXISTS idx_payment_requests_applicant ON payment_requests(applicant_account, created_at);
        CREATE INDEX IF NOT EXISTS idx_payment_requests_company ON payment_requests(company_entity_id, paid_at);
        CREATE INDEX IF NOT EXISTS idx_payment_requests_supplier ON payment_requests(supplier_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_supplier_accounts_supplier ON supplier_accounts(supplier_id, enabled);
        CREATE INDEX IF NOT EXISTS idx_offline_customers_owner ON offline_customers(owner_account, updated_at);
        CREATE INDEX IF NOT EXISTS idx_offline_orders_owner ON offline_orders(owner_account, order_date, created_at);
        CREATE INDEX IF NOT EXISTS idx_offline_orders_customer ON offline_orders(customer_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_offline_orders_invoice ON offline_orders(invoice_status, created_at);
        ''')
        user_columns={x['name'] for x in conn.execute('PRAGMA table_info(users)')}
        if 'supplier_id' not in user_columns: conn.execute("ALTER TABLE users ADD COLUMN supplier_id TEXT DEFAULT ''")
        if 'allowed_units' not in user_columns: conn.execute("ALTER TABLE users ADD COLUMN allowed_units TEXT DEFAULT '[]'")
        if 'customer_channels' not in user_columns: conn.execute("ALTER TABLE users ADD COLUMN customer_channels TEXT DEFAULT '[]'")
        order_columns={x['name'] for x in conn.execute('PRAGMA table_info(orders)')}
        services.order_videos.initialize(conn)
        services.order_deletion.initialize(conn)
        additions={'charge_cancelled':"INTEGER NOT NULL DEFAULT 0",'supplier_resolution':"TEXT NOT NULL DEFAULT ''",'cod_amount':"TEXT NOT NULL DEFAULT ''",'service_flag':"TEXT NOT NULL DEFAULT ''",'supplier_model':"TEXT NOT NULL DEFAULT ''",'merged_into':"TEXT NOT NULL DEFAULT ''",'linked_drafts':"TEXT NOT NULL DEFAULT '[]'",'received_date':"TEXT NOT NULL DEFAULT ''",'fault_detail':"TEXT DEFAULT ''",'fault_images':"TEXT DEFAULT '[]'",'fault_videos':"TEXT DEFAULT '[]'",'videos':"TEXT DEFAULT '[]'",'urgent':'INTEGER DEFAULT 0','urgent_at':"TEXT DEFAULT ''",'urgent_by':"TEXT DEFAULT ''",'charge_required':'INTEGER','repair_revision':'INTEGER DEFAULT 0','repair_seen_revision':'INTEGER DEFAULT 0','repair_audit':"TEXT DEFAULT '[]'",'repair_note':"TEXT DEFAULT ''",'fee_reconfirm':'INTEGER DEFAULT 0','fee_resume_status':'INTEGER DEFAULT -1','warranty_status':"TEXT DEFAULT ''",'billing_record':"TEXT DEFAULT '{}'",'billing_audit':"TEXT DEFAULT '[]'",'customer_charge_amount':"TEXT DEFAULT ''",'supplier_payment_amount':"TEXT DEFAULT ''",'purchase_date':"TEXT DEFAULT ''",'address':"TEXT DEFAULT ''",'customer_channel':"TEXT DEFAULT ''",'customer_id':"TEXT DEFAULT ''",'invoice_status':"TEXT DEFAULT 'pending'",'invoice_details':"TEXT DEFAULT ''",'invoice_entity':"TEXT DEFAULT ''",'customer_invoice_company':"TEXT DEFAULT ''",'owner_service_account':"TEXT DEFAULT ''",'service_private_note':"TEXT DEFAULT ''",'service_private_notes':"TEXT DEFAULT '[]'",'service_messages':"TEXT DEFAULT '[]'",'repair_mode':"TEXT DEFAULT 'internal'",'supplier_id':"TEXT DEFAULT ''",'supplier_name':"TEXT DEFAULT ''",'supplier_out_tracking':"TEXT DEFAULT ''",'supplier_received_at':"TEXT DEFAULT ''",'supplier_diagnosis':"TEXT DEFAULT ''",'supplier_quote':"TEXT DEFAULT ''",'customer_final_fee':"TEXT DEFAULT ''",'charge_company':"TEXT DEFAULT ''",'collection_entity':"TEXT DEFAULT ''",'payment_method':"TEXT DEFAULT ''",'charged_at':"TEXT DEFAULT ''",'charge_invoice_required':"INTEGER DEFAULT 0",'charge_proof_images':"TEXT DEFAULT '[]'",'supplier_result':"TEXT DEFAULT ''",'supplier_return_tracking':"TEXT DEFAULT ''",'repair_round':"INTEGER DEFAULT 0"}
        for column,definition in additions.items():
            if column not in order_columns: conn.execute(f'ALTER TABLE orders ADD COLUMN {column} {definition}')
        conn.execute("UPDATE orders SET service_flag='' WHERE status=4 AND service_flag!=''")
        refund_columns={x['name'] for x in conn.execute('PRAGMA table_info(refunds)')}
        refund_additions={'audit_by':"TEXT DEFAULT ''",'audit_at':"TEXT DEFAULT ''",'payment_by':"TEXT DEFAULT ''",'payment_at':"TEXT DEFAULT ''",'planned_pay_date':"TEXT DEFAULT ''"}
        for column,definition in refund_additions.items():
            if column not in refund_columns: conn.execute(f'ALTER TABLE refunds ADD COLUMN {column} {definition}')
        services.table_layouts.init(conn)
        if fresh:
            from core.bootstrap import initial_admin
            conn.execute("""INSERT INTO users(name,account,role,salt,password_hash,created_at,enabled,approved)
                            VALUES(:name,:account,:role,:salt,:password_hash,:created_at,1,1)""", initial_admin())
        services.master.initialize(conn)
        services.finance_tasks.init(conn)
        services.finance_weekly.init(conn)
        services.purchase_records.init(conn)
        services.research_workspace.init(conn)
        services.service_knowledge.init(conn)
        services.knowledge_library.init(conn)
        if 'knowledge_enabled' not in {r['name'] for r in conn.execute('PRAGMA table_info(users)')}:
            conn.execute('ALTER TABLE users ADD COLUMN knowledge_enabled INTEGER NOT NULL DEFAULT 0')
            for column in ('service_modules','repair_modules','research_modules'):
                for row in conn.execute(f'SELECT id,{column} FROM users WHERE {column} IS NOT NULL').fetchall():
                    modules=services.json.loads(row[column])
                    if 'knowledge' in modules:
                        conn.execute(f'UPDATE users SET {column}=? WHERE id=?',(services.json.dumps([m for m in modules if m!='knowledge']),row['id']))
        services.research_projects.init(conn)
        services.purchase_weekly.init(conn)
        services.work_records.init(conn)
        services.job_guides.init(conn)
        services.workspace_notes.init(conn)
        services.offline.initialize(conn)
        services.repair_unit_types.initialize(conn)
        services.payment_workflow.initialize(conn)
        services.payment_units.initialize(conn)
        services.concurrency.initialize(conn)
        services.order_messages.initialize(conn)
        services.return_orders.initialize(conn)
        services.update_logs.initialize(conn)
        services.repair_customers.init(conn)
        from core.cache_schema import initialize_sqlite
        initialize_sqlite(conn)
        conn.execute('PRAGMA optimize')
    services.order_deletion.cleanup(services)
