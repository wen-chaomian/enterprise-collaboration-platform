"""Persistent per-kind unit numbering and supplier account validation."""
SUPPLIER_TYPES = ('联测生产用', '科维曼', '内窥镜', '运费', '房租', '其他')

def supplier_type(value):
    value = str(value or '').strip()
    if value and value not in SUPPLIER_TYPES:
        raise ValueError('请选择有效的供应商类型')
    return value

def initialize(conn):
    columns = {r['name'] for r in conn.execute('PRAGMA table_info(payment_suppliers)')}
    for name in ('supplier_type', 'deleted_at'):
        if name not in columns:
            conn.execute(f"ALTER TABLE payment_suppliers ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
    conn.execute('CREATE TABLE IF NOT EXISTS payment_unit_numbers(number INTEGER NOT NULL, kind TEXT NOT NULL, unit_id TEXT NOT NULL, PRIMARY KEY(kind,number), UNIQUE(kind,unit_id))')
    for table in ('payment_suppliers','company_entities'):
        if 'unit_code' not in {r['name'] for r in conn.execute(f'PRAGMA table_info({table})')}:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN unit_code TEXT NOT NULL DEFAULT ''")
    rows=conn.execute("SELECT 'payment_suppliers' kind,id,created_at FROM payment_suppliers UNION ALL SELECT 'company_entities',id,created_at FROM company_entities ORDER BY created_at,kind,id").fetchall()
    for row in rows:
        if not conn.execute('SELECT 1 FROM payment_unit_numbers WHERE kind=? AND unit_id=?',(row['kind'],row['id'])).fetchone():
            conn.execute('INSERT INTO payment_unit_numbers(kind,unit_id,number) SELECT ?,?,COALESCE(MAX(number),0)+1 FROM payment_unit_numbers WHERE kind=?',(row['kind'],row['id'],row['kind']))
        number=conn.execute('SELECT number FROM payment_unit_numbers WHERE kind=? AND unit_id=?',(row['kind'],row['id'])).fetchone()[0]
        conn.execute(f"UPDATE {row['kind']} SET unit_code=? WHERE id=? AND unit_code=''",(f'G{number:03d}',row['id']))
    for table in ('payment_suppliers','company_entities'):
        conn.execute(f'''CREATE TRIGGER IF NOT EXISTS {table}_number AFTER INSERT ON {table} BEGIN
            INSERT INTO payment_unit_numbers(kind,unit_id,number) SELECT '{table}',NEW.id,COALESCE(MAX(number),0)+1 FROM payment_unit_numbers WHERE kind='{table}';
            UPDATE {table} SET unit_code=printf('G%03d',(SELECT number FROM payment_unit_numbers WHERE kind='{table}' AND unit_id=NEW.id)) WHERE id=NEW.id;
        END''')
    if 'deleted_at' not in {r['name'] for r in conn.execute('PRAGMA table_info(supplier_accounts)')}:
        conn.execute("ALTER TABLE supplier_accounts ADD COLUMN deleted_at TEXT NOT NULL DEFAULT ''")

    if 'company_type' not in {r['name'] for r in conn.execute('PRAGMA table_info(supplier_accounts)')}:
        conn.execute("ALTER TABLE supplier_accounts ADD COLUMN company_type TEXT NOT NULL DEFAULT '小规模'")

def validate_account(data):
    values={key:str(data.get(key,'')).strip() for key in ('accountName','bankName','bankBranch','accountNo')}
    if any(not values[key] for key in ('accountName','bankName','accountNo')):
        raise ValueError('请填写账户名称、开户银行和收款账号')
    values['companyType']=data.get('companyType','小规模')
    if values['companyType'] not in ('小规模','一般纳税人'): raise ValueError('请选择有效公司类型')
    return values
