from shared import record_audit
from core import concurrency
from modules.repair import repair_unit_types
from modules.repair import service_modules
from modules.work import finance_tasks
from modules.research import research_workspace
from modules.repair import repair_modules
from modules.knowledge import knowledge_library
"""Admin-maintained after-sales catalog. No finance UI or payment-flow changes."""
import json
import secrets

ACTIVE_ROLES=frozenset({'admin','service','purchase','finance','cashier','repair','supplier','research','boss','tax'})

class MasterData:
    def __init__(self, db, now, password_hash):
        self.db, self.now, self.password_hash = db, now, password_hash

    @staticmethod
    def loads(value):
        return json.loads(value or '[]')

    def bump(self, conn):
        conn.execute("INSERT INTO system_settings(key,value) VALUES('business_config_revision',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (secrets.token_hex(16),))

    def revision(self, conn):
        row=conn.execute("SELECT value FROM system_settings WHERE key='business_config_revision'").fetchone()
        return row[0] if row else ''

    def initialize(self, conn):
        conn.execute('CREATE TABLE IF NOT EXISTS retired_role_accounts(user_id INTEGER PRIMARY KEY,deleted_at TEXT NOT NULL,deleted_by INTEGER NOT NULL)')
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS product_brands(id TEXT PRIMARY KEY,name TEXT UNIQUE NOT NULL,sort_order INTEGER NOT NULL DEFAULT 0,enabled INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS customer_sources(id TEXT PRIMARY KEY,name TEXT UNIQUE NOT NULL,sort_order INTEGER NOT NULL DEFAULT 0,enabled INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS repair_units(id TEXT PRIMARY KEY,name TEXT UNIQUE NOT NULL,kind TEXT NOT NULL DEFAULT 'supplier',sort_order INTEGER NOT NULL DEFAULT 0,enabled INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS configuration_audit(id INTEGER PRIMARY KEY,category TEXT NOT NULL,target_id TEXT NOT NULL,operator_id INTEGER,operator_name TEXT NOT NULL,created_at TEXT NOT NULL,before_json TEXT NOT NULL,after_json TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS account_history(account TEXT PRIMARY KEY,user_id INTEGER NOT NULL);
        ''')
        columns={r['name'] for r in conn.execute('PRAGMA table_info(users)')}
        for key,definition in {'source_mode':"TEXT NOT NULL DEFAULT 'assigned'",'source_ids':"TEXT NOT NULL DEFAULT '[]'",'default_source_id':"TEXT NOT NULL DEFAULT ''"}.items():
            if key not in columns: conn.execute(f'ALTER TABLE users ADD COLUMN {key} {definition}')
        if 'repair_modules' not in columns:
            conn.execute('ALTER TABLE users ADD COLUMN repair_modules TEXT')
        if 'service_modules' not in columns:
            default=json.dumps(list(service_modules.DEFAULT_MODULES))
            conn.execute("ALTER TABLE users ADD COLUMN service_modules TEXT NOT NULL DEFAULT '"+default+"'")
            self.bump(conn)
        if 'brand_ids' not in columns:
            conn.execute("ALTER TABLE users ADD COLUMN brand_ids TEXT NOT NULL DEFAULT '[]'")
        # Existing accounts retain access on upgrade; newly created accounts require assignment.
        if 'company_mode' not in columns:
            conn.execute("ALTER TABLE users ADD COLUMN company_mode TEXT NOT NULL DEFAULT 'assigned'")
            conn.execute("UPDATE users SET company_mode='all'")
            self.bump(conn)
        if 'company_ids' not in columns:
            conn.execute("ALTER TABLE users ADD COLUMN company_ids TEXT NOT NULL DEFAULT '[]'")
        columns={r['name'] for r in conn.execute('PRAGMA table_info(orders)')}
        for key,definition in {'owner_service_user_id':'INTEGER','customer_source_id':"TEXT NOT NULL DEFAULT ''"}.items():
            if key not in columns: conn.execute(f'ALTER TABLE orders ADD COLUMN {key} {definition}')
        columns={r['name'] for r in conn.execute('PRAGMA table_info(company_entities)')}
        for key,definition in {'after_sales_enabled':'INTEGER NOT NULL DEFAULT 0','sort_order':'INTEGER NOT NULL DEFAULT 0'}.items():
            if key not in columns: conn.execute(f'ALTER TABLE company_entities ADD COLUMN {key} {definition}')
        if conn.execute("SELECT 1 FROM system_settings WHERE key='catalog_migrated_v1'").fetchone(): return
        # Preserve identifiers of historical custom units, without guessing matches.
        for r in conn.execute("SELECT DISTINCT supplier_id,supplier_name FROM orders WHERE supplier_id!=''").fetchall():
            if not conn.execute('SELECT 1 FROM repair_units WHERE id=?',(r[0],)).fetchone():
                name=r[1] or r[0]
                if conn.execute('SELECT 1 FROM repair_units WHERE name=?',(name,)).fetchone(): name+='（'+r[0]+'）'
                conn.execute('INSERT INTO repair_units(id,name,enabled) VALUES(?,?,0)',(r[0],name))
        source_names=[]
        users=conn.execute('SELECT * FROM users').fetchall()
        for user in users: source_names.extend(self.loads(user['customer_channels']))
        source_names.extend(r[0] for r in conn.execute("SELECT DISTINCT customer_channel FROM orders WHERE customer_channel!=''"))
        for i,name in enumerate(dict.fromkeys(source_names)):
            conn.execute('INSERT OR IGNORE INTO customer_sources(id,name,sort_order) VALUES(?,?,?)',('SRC'+secrets.token_hex(8),name,i))
        lookup={r['name']:r['id'] for r in conn.execute('SELECT * FROM customer_sources')}
        for user in users:
            names=self.loads(user['customer_channels'])
            conn.execute('UPDATE users SET source_mode=?,source_ids=? WHERE id=?',('assigned' if names else 'all',json.dumps([lookup[n] for n in names]),user['id']))
            conn.execute('INSERT INTO account_history(account,user_id) VALUES(?,?) ON CONFLICT DO NOTHING',(user['account'],user['id']))
        for name,sid in lookup.items(): conn.execute("UPDATE orders SET customer_source_id=? WHERE customer_channel=? AND customer_source_id=''",(sid,name))
        # Only exact account matches establish identity; ambiguous display names stay unlinked.
        conn.execute("UPDATE orders SET owner_service_user_id=(SELECT id FROM users WHERE account=orders.owner_service_account) WHERE owner_service_user_id IS NULL AND owner_service_account!=''")
        # Include previously entered billing entities as disabled historical choices.
        for name, in conn.execute("SELECT DISTINCT collection_entity FROM orders WHERE collection_entity!='' UNION SELECT DISTINCT invoice_entity FROM orders WHERE invoice_entity!=''").fetchall():
            if not conn.execute('SELECT 1 FROM company_entities WHERE name=? OR short_name=?',(name,name)).fetchone():
                conn.execute('INSERT INTO company_entities(id,name,short_name,after_sales_enabled,created_at,updated_at) VALUES(?,?,?,0,?,?)',('ASCO'+secrets.token_hex(8),name,name,self.now(),self.now()))
        conn.execute("INSERT INTO system_settings(key,value) VALUES('catalog_migrated_v1','1')")
        self.bump(conn)

    def units(self, conn=None):
        if conn is None:
            with self.db() as conn: return self.units(conn)
        return {r['id']:r['name'] for r in conn.execute('SELECT * FROM repair_units ORDER BY sort_order,id')}

    def user_public(self, user, conn=None, sources=None):
        if conn is None:
            with self.db() as conn: return self.user_public(user,conn,sources)
        user=dict(user)
        ids=self.loads(user.get('source_ids','[]'))
        if sources is None: sources=conn.execute('SELECT * FROM customer_sources WHERE enabled=1 ORDER BY sort_order,id').fetchall()
        mode=user.get('source_mode','assigned')
        channels=[r['name'] for r in sources if mode=='all' or r['id'] in ids]
        return {'id':user['id'],'name':user['name'],'account':user['account'],'role':user['role'],'supplierId':user['supplier_id'] or '',
                'repairUnitId':user['supplier_id'] or '', 'allowedRepairUnits':self.loads(user['allowed_units']),
                'customerChannels':channels,'sourceMode':mode,'sourceIds':ids,'defaultSourceId':user.get('default_source_id',''),
                'brandIds':self.loads(user.get('brand_ids','[]')),'repairModules':repair_modules.assigned(user),'researchModules':research_workspace.assigned(user),'taxModules':finance_tasks.tax_assigned(user),'financeModules':finance_tasks.assigned(user),'serviceModules':service_modules.assigned(user),
                'companyMode':user.get('company_mode','assigned'),'companyIds':self.loads(user.get('company_ids','[]')),
                'knowledgeEnabled':knowledge_library.assigned(user),
                'jobGuideEnabled':user['role']=='admin' or (user['role']!='supplier' and bool(user.get('job_guide_enabled',0))),'jobGuideEdit':user['role']=='admin' or (user['role']!='supplier' and bool(user.get('job_guide_edit',0))),
                'roleRetired':user['role'] not in ACTIVE_ROLES,'approved':bool(user['approved']),'enabled':bool(user['enabled']),'createdAt':user['created_at']}

    def company_filters(self, conn, person):
        allowed=set(person['companyIds'])
        rows=[dict(row) for row in conn.execute(
            'SELECT id,name,short_name,enabled,after_sales_enabled FROM company_entities ORDER BY sort_order,id')]
        aliases={row['id']:{row['name'],row['short_name']} for row in rows}
        for audit in conn.execute("SELECT target_id,before_json,after_json FROM configuration_audit WHERE category IN ('companies','company_entities')"):
            if audit['target_id'] not in aliases: continue
            for field in ('before_json','after_json'):
                value=record_audit.parse(audit[field])
                aliases[audit['target_id']].update((value.get('name',''),value.get('short_name','')))
        # Ambiguous names stay as historical options rather than merging different entities.
        owners={}
        for ident,names in aliases.items():
            for name in names:
                if name.strip(): owners.setdefault(name.strip(),set()).add(ident)
        return [{'id':row['id'],'label':row['short_name'] or row['name'],
                 'enabled':bool(row['enabled'] and row['after_sales_enabled']),
                 'aliases':sorted(name for name,ids in owners.items() if ids=={row['id']})}
                for row in rows if person['companyMode']=='all' or row['id'] in allowed]

    def snapshot(self, user, admin=False):
        with self.db() as conn:
            fresh=conn.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone()
            from core.read_cache import table_projection
            def read_catalog():
                return {
                    'sources':[dict(r) for r in conn.execute('SELECT * FROM customer_sources ORDER BY sort_order,id')],
                    'brands':[dict(r) for r in conn.execute('SELECT * FROM product_brands ORDER BY sort_order,id')],
                    'units':[dict(r) for r in conn.execute('SELECT * FROM repair_units ORDER BY sort_order,id')],
                    'companies':[dict(r) for r in conn.execute('SELECT id,name,short_name,enabled,after_sales_enabled,sort_order FROM company_entities ORDER BY sort_order,id')],
                }
            catalog=table_projection(conn,('customer_sources','product_brands','repair_units','company_entities'),
                                     'master-catalog',[],1800,read_catalog)
            sources,brands,units,companies=(catalog[k] for k in ('sources','brands','units','companies'))
            enabled_sources=[r for r in sources if r['enabled']]
            person=self.user_public(fresh,conn,enabled_sources)
            for company in companies:company['enabled']=bool(company['enabled'] and company['after_sales_enabled'])
            if not admin:
                brands=[r for r in brands if r['enabled'] and r['id'] in person['brandIds']]
                sources=[r for r in sources if r['enabled'] and (person['sourceMode']=='all' or r['id'] in person['sourceIds'])]
                companies=[r for r in companies if r['enabled'] and (person['companyMode']=='all' or r['id'] in person['companyIds'])] if fresh['role']=='service' else []
            result={'revision':self.revision(conn),'user':person,'sources':sources,'units':units,'companies':companies,'brands':brands}
            result['companyFilters']=self.company_filters(conn,person) if fresh['role']=='service' else []
            if admin:
                result['users']=[{**self.user_public(r,conn,enabled_sources),'recordVersion':concurrency.version(r)} for r in conn.execute('SELECT * FROM users WHERE id NOT IN (SELECT user_id FROM retired_role_accounts) ORDER BY id')]
                for category,table in {'sources':'customer_sources','units':'repair_units','companies':'company_entities','brands':'product_brands'}.items():
                    versions={r['id']:concurrency.version(r) for r in conn.execute(f'SELECT * FROM {table}')}
                    for item in result[category]: item['recordVersion']=versions[item['id']]
                result['audit']=record_audit.decorate(conn,[dict(r) for r in conn.execute('SELECT * FROM configuration_audit ORDER BY id DESC LIMIT 100')])
            return result

    def audit(self, conn, category, target, actor, before, after):
        before=record_audit.snapshot(conn,category,target,before)
        after=record_audit.snapshot(conn,category,target,after)
        def clean(value): return {k:v for k,v in dict(value or {}).items() if k not in ('password_hash','salt')}
        conn.execute('INSERT INTO configuration_audit(category,target_id,operator_id,operator_name,created_at,before_json,after_json) VALUES(?,?,?,?,?,?,?)',
                     (category,str(target),actor['id'],actor['name'],self.now(),json.dumps(clean(before),ensure_ascii=False),json.dumps(clean(after),ensure_ascii=False)))
        self.bump(conn)

    def save_catalog(self, category, ident, data, actor):
        table={'sources':'customer_sources','units':'repair_units','companies':'company_entities','brands':'product_brands'}.get(category)
        if not table: raise ValueError('配置类别不正确')
        name=str(data.get('name','')).strip()
        if not name or len(name)>100: raise ValueError('请填写名称，最多100字')
        sort=data.get('sortOrder',0)
        if type(sort) is not int or not 0<=sort<=99999: raise ValueError('排序须为0至99999的整数')
        if type(data.get('enabled',True)) is not bool: raise ValueError('启停状态不正确')
        enabled=int(data.get('enabled',True))
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            concurrency.actor(conn,actor)
            old=conn.execute(f'SELECT * FROM {table} WHERE id=?',(ident,)).fetchone() if ident else None
            if ident and not old: raise ValueError('资料不存在')
            if old and data.get('expectedRecordVersion'):
                concurrency.check(old,data['expectedRecordVersion'])
            elif old:
                # Compatibility for older clients; current editors check only their target record.
                if not data.get('expectedRevision'): raise concurrency.Conflict('缺少配置版本，请重新打开资料后提交')
                if data['expectedRevision']!=self.revision(conn): raise concurrency.Conflict('后台配置已更新，当前输入已保留，请刷新配置后重试')
            if category=='units':
                kind=data.get('kind',old['kind'] if old else 'supplier')
                if kind not in repair_unit_types.KINDS: raise ValueError('请选择正确的维修单位类型')
                if old and old['kind']!=kind:
                    if conn.execute("SELECT 1 FROM orders WHERE supplier_id=? AND status!=4 AND merged_into='' LIMIT 1",(ident,)).fetchone() or conn.execute("SELECT 1 FROM return_orders WHERE supplier_id=? AND status!='completed' LIMIT 1",(ident,)).fetchone():
                        raise ValueError('该单位还有未完结维修单/退货单，请先完成处理或调整订单维修单位后再修改类型')
                    expected_role={'internal':'repair','supplier':'supplier','other':''}[kind]
                    if conn.execute("SELECT 1 FROM users WHERE supplier_id=? AND role IN ('repair','supplier') AND role!=? LIMIT 1",(ident,expected_role)).fetchone():
                        raise ValueError('该单位已绑定维修/供应商账号，请先在用户管理调整绑定，再修改类型')
            if category=='units' and old and kind in ('internal','other') and not enabled: raise ValueError('我司维修部和其他供应商为保留业务入口，不能停用')
            duplicate=conn.execute(f'SELECT id FROM {table} WHERE name=? AND id<>?',(name,ident or '')).fetchone()
            if duplicate: raise ValueError('名称已经存在')
            ident=ident or {'sources':'SRC','units':'UNIT','companies':'ASCO','brands':'BRAND'}[category]+secrets.token_hex(8)
            if category=='companies':
                short=str(data.get('shortName','')).strip() or name
                if len(short)>100: raise ValueError('简称最多100字')
                # Keep name-based older clients unambiguous while recording stable IDs.
                if conn.execute('SELECT 1 FROM company_entities WHERE id<>? AND (name IN (?,?) OR short_name IN (?,?))',(ident,name,short,name,short)).fetchone(): raise ValueError('公司名称/简称与现有资料重复')
                if old:
                    conn.execute('UPDATE company_entities SET name=?,short_name=?,enabled=?,after_sales_enabled=?,sort_order=?,updated_at=? WHERE id=?',(name,short,enabled,enabled,sort,self.now(),ident))
                else:
                    conn.execute('INSERT INTO company_entities(id,name,short_name,after_sales_enabled,sort_order,created_at,updated_at) VALUES(?,?,?,?,?,?,?)',(ident,name,short,enabled,sort,self.now(),self.now()))
            elif category=='units':
                if old:
                    conn.execute('UPDATE repair_units SET name=?,kind=?,enabled=?,sort_order=? WHERE id=?',(name,kind,enabled,sort,ident))
                else:
                    conn.execute('INSERT INTO repair_units(id,name,kind,enabled,sort_order) VALUES(?,?,?,?,?)',(ident,name,kind,enabled,sort))
            elif old:
                conn.execute(f'UPDATE {table} SET name=?,enabled=?,sort_order=? WHERE id=?',(name,enabled,sort,ident))
            else: conn.execute(f'INSERT INTO {table}(id,name,enabled,sort_order) VALUES(?,?,?,?)',(ident,name,enabled,sort))
            if category=='units': conn.execute('UPDATE orders SET supplier_name=? WHERE supplier_id=?',(name,ident))
            new=conn.execute(f'SELECT * FROM {table} WHERE id=?',(ident,)).fetchone()
            self.audit(conn,category,ident,actor,old,new)
        return dict(new)

    def unit_kind(self, uid, conn=None):
        if conn is None:
            with self.db() as conn: return self.unit_kind(uid,conn)
        row=conn.execute('SELECT kind FROM repair_units WHERE id=?',(uid,)).fetchone()
        if not row: raise ValueError('维修单位不存在，请重新选择')
        return row['kind']

    def validate_unit(self, conn, uid, previous=None):
        row=conn.execute('SELECT * FROM repair_units WHERE id=?',(uid,)).fetchone()
        if not row or (not row['enabled'] and uid!=previous): raise ValueError('维修单位已停用/不存在，请重新选择')
        return row['name']

    def validate_source(self, conn, user, name, previous=None):
        if previous and name==previous['customer_channel']:
            return previous['customer_source_id']
        fresh=conn.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone()
        if not fresh: raise PermissionError('客服账号不存在')
        permitted=self.user_public(fresh,conn)['customerChannels']
        if not permitted: raise ValueError('尚未分配客户来源，请联系管理员配置后新建订单')
        if not name or name not in permitted: raise ValueError('请选择当前账号可用的客户来源')
        return conn.execute('SELECT id FROM customer_sources WHERE name=? AND enabled=1',(name,)).fetchone()['id']

    def validate_brand(self, conn, user, name, previous=''):
        if previous and name == previous: return
        fresh=conn.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone()
        row=conn.execute('SELECT id FROM product_brands WHERE name=? AND enabled=1',(name,)).fetchone()
        if not row or row['id'] not in self.loads(fresh['brand_ids']):
            raise PermissionError('该品牌未分配给当前客服/已停用，请联系管理员配置')

    def check_company_access(self, conn, user, name, previous=''):
        if not name or name==previous or user is None: return
        fresh=conn.execute('SELECT * FROM users WHERE id=?',(user['id'],)).fetchone()
        if not fresh: raise PermissionError('客服账号不存在')
        if fresh['role']!='service' or fresh['company_mode']=='all': return
        row=conn.execute('SELECT id FROM company_entities WHERE (name=? OR short_name=?) AND enabled=1 AND after_sales_enabled=1',(name,name)).fetchone()
        if not row or row['id'] not in self.loads(fresh['company_ids']):
            raise PermissionError('该公司主体未分配给当前客服/已停用，请联系管理员配置')

    def billing_entity(self, conn, name, previous='', user=None):
        if name==previous: return None  # Unchanged historical receipts retain their snapshot.
        self.check_company_access(conn,user,name,previous)
        row=conn.execute('SELECT id FROM company_entities WHERE (name=? OR short_name=?) AND enabled=1 AND after_sales_enabled=1',(name,name)).fetchone()
        if not row: raise ValueError('公司主体已停用/不存在，请重新选择')
        return row['id']

    def delete_retired_user(self, ident, actor):
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            concurrency.actor(conn,actor)
            if actor['role']!='admin': raise PermissionError('仅管理员可以删除账号')
            row=conn.execute('SELECT * FROM users WHERE id=?',(ident,)).fetchone()
            if not row: raise ValueError('账号不存在')
            if row['role'] in ACTIVE_ROLES: raise PermissionError('仅允许删除所属角色已被删除的残留账号')
            if conn.execute('SELECT 1 FROM retired_role_accounts WHERE user_id=?',(ident,)).fetchone(): raise ValueError('账号已删除')
            conn.execute('INSERT INTO retired_role_accounts VALUES(?,?,?)',(ident,self.now(),actor['id']))
            conn.execute('UPDATE users SET enabled=0,approved=0 WHERE id=?',(ident,))
            conn.execute('DELETE FROM sessions WHERE user_id=?',(ident,))
            self.audit(conn,'users',ident,actor,dict(row),{'id':ident,'name':row['name'],'account':row['account'],'role':row['role'],'deleted':True})
        return {'deleted':True}

    def save_user(self, ident, data, actor):
        roles=ACTIVE_ROLES
        with self.db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            concurrency.actor(conn,actor)
            old=conn.execute('SELECT * FROM users WHERE id=?',(ident,)).fetchone() if ident else None
            if ident and not old: raise ValueError('用户不存在')
            if old and (old['role'] not in ACTIVE_ROLES or conn.execute('SELECT 1 FROM retired_role_accounts WHERE user_id=?',(ident,)).fetchone()): raise PermissionError('该角色已删除，残留账号仅允许删除')
            if old and data.get('expectedRecordVersion'):
                concurrency.check(old,data['expectedRecordVersion'])
            elif old:
                # Compatibility for older clients; current editors check only their target record.
                if not data.get('expectedRevision'): raise concurrency.Conflict('缺少配置版本，请重新打开资料后提交')
                if data['expectedRevision']!=self.revision(conn): raise concurrency.Conflict('后台配置已更新，当前输入已保留，请刷新配置后重试')
            values=dict(old) if old else {'name':'','account':'','role':'service','supplier_id':'','approved':1,'enabled':1,'allowed_units':'[]','customer_channels':'[]','source_mode':'assigned','source_ids':'[]','default_source_id':'','company_mode':'assigned','company_ids':'[]','brand_ids':'[]','service_modules':json.dumps(list(service_modules.DEFAULT_MODULES)),'created_at':self.now()}
            for external,internal in {'name':'name','account':'account','role':'role','repairUnitId':'supplier_id','sourceMode':'source_mode','defaultSourceId':'default_source_id','companyMode':'company_mode'}.items():
                if external in data: values[internal]=str(data[external]).strip()
            for key in ('approved','enabled'):
                if key in data:
                    if type(data[key]) is not bool: raise ValueError('启停及审核状态不正确')
                    values[key]=int(data[key])
            if not values['name'] or len(values['name'])>100 or not 3<=len(values['account'])<=64 or any(c.isspace() for c in values['account']): raise ValueError('请填写姓名和3至64位无空格账号')
            if values['role'] not in roles: raise ValueError('角色不正确')
            alias=conn.execute('SELECT 1 FROM account_history WHERE ACCOUNT_KEY(account)=ACCOUNT_KEY(?) AND user_id<>?',(values['account'],ident or -1)).fetchone()
            if alias or conn.execute('SELECT 1 FROM users WHERE ACCOUNT_KEY(account)=ACCOUNT_KEY(?) AND id<>?',(values['account'],ident or -1)).fetchone(): raise ValueError('该账号已使用（账号不区分大小写），不能重复使用他人的历史账号')
            if values['role'] in ('repair','supplier'):
                unit=conn.execute('SELECT * FROM repair_units WHERE id=?',(values['supplier_id'],)).fetchone()
                if not unit or unit['kind']=='other' or (values['role']=='repair')!=(unit['kind']=='internal'): raise ValueError('我司维修角色须绑定我司维修部；供应商角色须绑定外部维修单位')
                self.validate_unit(conn,values['supplier_id'],old['supplier_id'] if old else None)
            else: values['supplier_id']=''
            if 'allowedRepairUnits' in data:
                ids=data['allowedRepairUnits']
                if not isinstance(ids,list) or any(x not in self.units(conn) for x in ids): raise ValueError('可分配维修单位不正确')
                values['allowed_units']=json.dumps(list(dict.fromkeys(ids)))
            if 'customerChannels' in data and 'sourceIds' not in data:
                # Accept the old admin API only for existing catalog entries.
                names=data['customerChannels'];ids=[]
                for name in names:
                    item=conn.execute('SELECT id FROM customer_sources WHERE name=?',(name,)).fetchone()
                    if not item: raise ValueError('请先在客户来源管理中新增来源')
                    ids.append(item['id'])
                data={**data,'sourceIds':ids,'sourceMode':'assigned'}
                values['source_mode']='assigned'
            if 'sourceIds' in data:
                ids=data['sourceIds']
                if not isinstance(ids,list) or any(not conn.execute('SELECT 1 FROM customer_sources WHERE id=?',(x,)).fetchone() for x in ids): raise ValueError('客户来源不正确')
                values['source_ids']=json.dumps(list(dict.fromkeys(ids)))
            if not old or old['role']!=values['role']:
                values['job_guide_enabled']=int(values['role'] in ('purchase','finance','repair','cashier','research','tax'))
            for external,internal in (('jobGuideEnabled','job_guide_enabled'),('jobGuideEdit','job_guide_edit')):
                if external in data:
                    if type(data[external]) is not bool: raise ValueError('岗位工作指引权限不正确')
                    values[internal]=int(data[external])
            if values['role']=='supplier': values['job_guide_enabled']=0
            if not values.get('job_guide_enabled'): values['job_guide_edit']=0
            if not old or old['role']!=values['role']:
                values['knowledge_enabled']=0
            if values['role'] in knowledge_library.FLAG_ROLES and 'knowledgeEnabled' in data:
                if type(data['knowledgeEnabled']) is not bool:raise ValueError('知识库权限不正确')
                values['knowledge_enabled']=int(data['knowledgeEnabled'])
            if 'repairModules' in data:
                ids=data['repairModules']
                if not isinstance(ids,list) or any(not isinstance(x,str) or x not in repair_modules.MODULES for x in ids): raise ValueError('维修端模块配置不正确')
                values['repair_modules']=json.dumps([x for x in dict.fromkeys(ids) if x!='knowledge' or values['role']=='repair'])
            if 'researchModules' in data:
                ids=data['researchModules']
                if not isinstance(ids,list) or any(x not in research_workspace.MODULES for x in ids):raise ValueError('研发模块配置不正确')
                values['research_modules']=json.dumps([x for x in dict.fromkeys(ids) if x!='knowledge' or values['role']=='research'])
            if 'taxModules' in data:
                ids=data['taxModules']
                if not isinstance(ids,list) or any(not isinstance(x,str) or x not in finance_tasks.TAX_MODULES for x in ids):raise ValueError('财税订单模块配置不正确')
                values['tax_modules']=json.dumps(list(dict.fromkeys(ids)))
            if 'financeModules' in data:
                ids=data['financeModules']
                if not isinstance(ids,list) or any(x not in finance_tasks.MODULES for x in ids):raise ValueError('财务模块配置不正确')
                values['finance_modules']=json.dumps(list(dict.fromkeys(ids)))
            if 'serviceModules' in data:
                ids=data['serviceModules']
                if not isinstance(ids,list) or any(not isinstance(x,str) or x not in service_modules.MODULES for x in ids): raise ValueError('客服模块配置不正确')
                values['service_modules']=json.dumps([x for x in dict.fromkeys(ids) if x!='knowledge' or values['role']=='service'])
            if 'brandIds' in data:
                ids=data['brandIds']
                if not isinstance(ids,list) or any(not isinstance(x,str) or not conn.execute('SELECT 1 FROM product_brands WHERE id=?',(x,)).fetchone() for x in ids): raise ValueError('指定品牌不正确')
                values['brand_ids']=json.dumps(list(dict.fromkeys(ids)))
            if 'companyIds' in data:
                ids=data['companyIds']
                if not isinstance(ids,list) or any(not isinstance(x,str) or not conn.execute('SELECT 1 FROM company_entities WHERE id=?',(x,)).fetchone() for x in ids): raise ValueError('指定公司主体不正确')
                values['company_ids']=json.dumps(list(dict.fromkeys(ids)))
            if values['company_mode'] not in ('all','assigned'): raise ValueError('请选择全部公司主体/指定公司主体')
            if values['source_mode'] not in ('all','assigned'): raise ValueError('请选择全部来源/指定来源')
            default=values['default_source_id']
            if default:
                item=conn.execute('SELECT * FROM customer_sources WHERE id=? AND enabled=1',(default,)).fetchone()
                if not item or (values['source_mode']=='assigned' and default not in self.loads(values['source_ids'])): raise ValueError('默认来源必须在可用来源内')
            if old and old['role']=='admin' and old['enabled'] and old['approved'] and (values['role']!='admin' or not values['enabled'] or not values['approved']):
                if not conn.execute("SELECT 1 FROM users WHERE role='admin' AND enabled=1 AND approved=1 AND id<>?",(ident,)).fetchone(): raise ValueError('至少保留一个启用且已审核的管理员')
            password=str(data.get('password',''))
            if not old and not password: raise ValueError('请填写初始密码')
            if password:
                if len(password)<6: raise ValueError('密码至少6位')
                values['salt']=secrets.token_hex(12);values['password_hash']=self.password_hash(password,values['salt'])
            if old:
                fields={k:v for k,v in values.items() if k!='id'}
                conn.execute('UPDATE users SET '+','.join(k+'=?' for k in fields)+' WHERE id=?',(*fields.values(),ident))
            else:
                columns=list(values)
                ident=conn.execute('INSERT INTO users('+','.join(columns)+') VALUES('+','.join('?' for _ in columns)+') RETURNING id',tuple(values.values())).fetchone()[0]
            conn.execute('INSERT INTO account_history(account,user_id) VALUES(?,?) ON CONFLICT DO NOTHING',(values['account'],ident))
            if old:
                conn.execute('UPDATE orders SET owner_service=?,owner_service_account=? WHERE owner_service_user_id=?',(values['name'],values['account'],ident))
                if values['account']!=old['account']:
                    # Existing non-order modules still use account strings. Only their
                    # reference keys change; amounts, workflow and historical logs do not.
                    refs={'offline_customers':['owner_account'],'offline_orders':['owner_account'],'payment_requests':['applicant_account','finance_account','cashier_account'],'refunds':['created_by','processed_by','audit_by','payment_by']}
                    for table,columns in refs.items():
                        for column in columns: conn.execute(f'UPDATE {table} SET {column}=? WHERE {column}=?',(values['account'],old['account']))
                if password or any(values[k]!=old[k] for k in ('role','supplier_id','enabled','approved')):
                    conn.execute('DELETE FROM sessions WHERE user_id=?',(ident,))
            new=conn.execute('SELECT * FROM users WHERE id=?',(ident,)).fetchone()
            self.audit(conn,'users',ident,actor,old,{**dict(new),**({'password_reset':True} if password else {})})
            result=self.user_public(new,conn)
        return result
