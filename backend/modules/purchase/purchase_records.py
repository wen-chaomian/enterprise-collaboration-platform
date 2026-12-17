"""Account-private purchasing notes, separate from payment suppliers."""
from contextlib import nullcontext
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import uuid

FIELDS=('date','supplier','material','model','problem','solution','old_price','new_price','quantity')

def init(conn):
    conn.executescript('''CREATE TABLE IF NOT EXISTS purchase_record_suppliers(id TEXT PRIMARY KEY,owner_user_id INTEGER NOT NULL,name TEXT NOT NULL,deleted INTEGER NOT NULL DEFAULT 0);
    CREATE UNIQUE INDEX IF NOT EXISTS purchase_record_supplier_name ON purchase_record_suppliers(owner_user_id,name) WHERE deleted=0;
    CREATE TABLE IF NOT EXISTS purchase_records(id TEXT PRIMARY KEY,owner_user_id INTEGER NOT NULL,kind TEXT NOT NULL,date TEXT NOT NULL,supplier TEXT NOT NULL DEFAULT '',material TEXT NOT NULL,model TEXT NOT NULL DEFAULT '',problem TEXT NOT NULL DEFAULT '',solution TEXT NOT NULL DEFAULT '',old_price TEXT NOT NULL DEFAULT '',new_price TEXT NOT NULL DEFAULT '',quantity TEXT NOT NULL DEFAULT '');
    CREATE INDEX IF NOT EXISTS purchase_records_owner ON purchase_records(owner_user_id,kind);''')

def number(value):
    text=str(value).strip()
    if not text:raise ValueError('请填写单价和采购数量')
    try:n=Decimal(text)
    except InvalidOperation:raise ValueError('单价和数量必须是有效数字')
    if not n.is_finite() or n<0 or n>Decimal('1000000000') or n.as_tuple().exponent < -4:raise ValueError('单价和数量应为非负数，最多4位小数且不超过10亿')
    return format(n,'f')

def public(row):
    result=dict(row)
    if result['kind']=='changes':
        delta=Decimal(result['new_price'])-Decimal(result['old_price'])
        result['price_change']=format(delta,'f')
        result['difference']=format((delta*Decimal(result['quantity'])).quantize(Decimal('.01'),rounding=ROUND_HALF_UP),'f')
    return result

def handle(app,user,method,path,data,_conn=None):
    if user['role']!='purchase':raise PermissionError('仅采购账号可以使用此模块')
    with (nullcontext(_conn) if _conn is not None else app.db()) as conn:
        if method=='GET':
            kind=data.get('kind')
            if kind not in ('issues','changes'):raise ValueError('记录类型不正确')
            return {'items':[public(r) for r in conn.execute('SELECT r.*,s.name AS supplier_name FROM purchase_records r LEFT JOIN purchase_record_suppliers s ON s.id=r.supplier AND s.owner_user_id=r.owner_user_id WHERE r.owner_user_id=? AND r.kind=? ORDER BY r.rowid DESC',(user['id'],kind))], 'options':[dict(r) for r in conn.execute('SELECT * FROM purchase_record_suppliers WHERE owner_user_id=? ORDER BY rowid',(user['id'],))]}
        if not conn.in_transaction:conn.execute('BEGIN IMMEDIATE')
        if _conn is None and 'changes' in data:
            changes=data['changes']
            if not isinstance(changes,list) or len(changes)>1000:raise ValueError('批量修改数据不正确')
            ids=[x.get('id') for x in changes if isinstance(x,dict)]
            if len(ids)!=len(changes) or not all(ids) or len(set(ids))!=len(ids):raise ValueError('批量修改记录不正确')
            for change in changes:handle(app,user,'POST','/api/purchase-records',change,conn)
            return {'saved':len(changes)}
        option=path.endswith('/suppliers');table='purchase_record_suppliers' if option else 'purchase_records'
        ident=data.get('id');old=conn.execute('SELECT * FROM '+table+' WHERE id=? AND owner_user_id=?',(ident,user['id'])).fetchone() if ident else None
        if ident and not old:raise ValueError('记录不存在，请刷新')
        if data.get('delete') is True:
            if not old:raise ValueError('请选择要删除的记录')
            if option:conn.execute('UPDATE '+table+' SET deleted=1 WHERE id=?',(ident,))
            else:conn.execute('DELETE FROM '+table+' WHERE id=?',(ident,))
            app.master.audit(conn,table,ident,user,dict(old),{'deleted':True});return {'deleted':True}
        if option:
            name=str(data.get('name','')).strip()
            if not name or len(name)>100:raise ValueError('供应商名称需为1至100字')
            if old and old['deleted']:raise ValueError('选项已删除')
            if conn.execute('SELECT 1 FROM purchase_record_suppliers WHERE owner_user_id=? AND name=? AND deleted=0 AND id!=?',(user['id'],name,ident or '')).fetchone():raise ValueError('供应商名称已存在')
            values={'name':name}
        else:
            values={k:str(data.get(k,old[k] if old else '')).strip() for k in FIELDS}
            values['kind']=old['kind'] if old else data.get('kind')
            if values['kind'] not in ('issues','changes'):raise ValueError('记录类型不正确')
            try:date.fromisoformat(values['date'])
            except ValueError:raise ValueError('请选择有效日期')
            if not values['material']:raise ValueError('请填写物料名称')
            if any(len(v)>5000 for v in values.values()):raise ValueError('单个字段最多5000字')
            if values['supplier']:
                opt=conn.execute('SELECT * FROM purchase_record_suppliers WHERE id=? AND owner_user_id=?',(values['supplier'],user['id'])).fetchone()
                if not opt or (opt['deleted'] and (not old or old['supplier']!=values['supplier'])):raise ValueError('供应商选项不可用')
            if values['kind']=='changes':
                for k in ('old_price','new_price','quantity'):values[k]=number(values[k])
        if old:conn.execute('UPDATE '+table+' SET '+','.join(k+'=?' for k in values)+' WHERE id=?',(*values.values(),ident))
        else:
            ident=uuid.uuid4().hex;values['owner_user_id']=user['id'];conn.execute('INSERT INTO '+table+'(id,'+','.join(values)+') VALUES('+','.join('?' for _ in range(len(values)+1))+')',(ident,*values.values()))
        result=dict(conn.execute('SELECT * FROM '+table+' WHERE id=?',(ident,)).fetchone());app.master.audit(conn,table,ident,user,dict(old) if old else {},result)
        return result if option else public(result)
