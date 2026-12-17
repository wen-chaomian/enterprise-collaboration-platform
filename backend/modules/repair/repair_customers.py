"""Shared service customer templates, updated only by saved customer information."""
from modules.repair import service_modules

FIELDS = ('customer_id', 'customer_channel', 'address', 'product', 'supplier_id')
ACTIVE = "o.deleted_at='' AND o.merged_into=''"

def init(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS repair_customer_entries (
        order_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, channel TEXT NOT NULL,
        address TEXT NOT NULL, product TEXT NOT NULL, unit_id TEXT NOT NULL,
        save_seq INTEGER NOT NULL)""")
    conn.execute('CREATE INDEX IF NOT EXISTS repair_customer_id ON repair_customer_entries(customer_id)')
    backfill(conn)

def backfill(conn):
    """Fill missing history below saved templates; repeated startup is a no-op."""
    conn.execute("""INSERT INTO repair_customer_entries
      (order_id,customer_id,channel,address,product,unit_id,save_seq)
      SELECT id,trim(customer_id),coalesce(customer_channel,''),coalesce(address,''),
             coalesce(product,''),coalesce(supplier_id,''),
             (SELECT coalesce(min(save_seq),0) FROM repair_customer_entries)
               - count(*) OVER() + row_number() OVER(ORDER BY updated_at,id) - 1
      FROM orders o WHERE trim(customer_id)!='' AND """+ACTIVE+"""
        AND NOT EXISTS (SELECT 1 FROM repair_customer_entries e WHERE e.order_id=o.id)
      ON CONFLICT(order_id) DO NOTHING""")

def save(conn,row):
    cid=str(row['customer_id'] or '').strip()
    if not cid:
        conn.execute('DELETE FROM repair_customer_entries WHERE order_id=?',(row['id'],))
        return
    seq=conn.execute('SELECT coalesce(max(save_seq),0)+1 FROM repair_customer_entries').fetchone()[0]
    conn.execute("""INSERT INTO repair_customer_entries VALUES(?,?,?,?,?,?,?)
      ON CONFLICT(order_id) DO UPDATE SET customer_id=excluded.customer_id,
      channel=excluded.channel,address=excluded.address,product=excluded.product,
      unit_id=excluded.unit_id,save_seq=excluded.save_seq""",
      (row['id'],cid,row['customer_channel'] or '',row['address'] or '',row['product'] or '',row['supplier_id'] or '',seq))

def require(user):
    if user['role']!='service': raise PermissionError('仅客服可查看维修客户档案')
    service_modules.require(user,('repair',))

def read(conn,user,query):
    require(user)
    cid=query.get('customerId',[''])[0].strip()
    mode=query.get('mode',['list'])[0]
    page=max(1,int(query.get('page',['1'])[0]));size=100
    if mode=='history':
        if not cid: raise ValueError('请指定客户ID')
        where=ACTIVE+' AND e.customer_id=?'
        total=conn.execute('SELECT count(*) FROM repair_customer_entries e JOIN orders o ON o.id=e.order_id WHERE '+where,(cid,)).fetchone()[0]
        page=min(page,max(1,(total+size-1)//size))
        rows=conn.execute('SELECT o.id,o.tracking_no,o.created_at,o.product,o.status FROM repair_customer_entries e JOIN orders o ON o.id=e.order_id WHERE '+where+' ORDER BY o.updated_at DESC,o.id DESC LIMIT ? OFFSET ?',(cid,size,(page-1)*size)).fetchall()
        return {'items':[dict(x) for x in rows],'total':total,'page':page}
    base="""WITH ranked AS (SELECT e.*,count(*) OVER(PARTITION BY e.customer_id) AS order_count,
      row_number() OVER(PARTITION BY e.customer_id ORDER BY e.save_seq DESC) AS position
      FROM repair_customer_entries e JOIN orders o ON o.id=e.order_id WHERE """+ACTIVE+") "
    if mode=='lookup':
        row=conn.execute(base+'SELECT * FROM ranked WHERE position=1 AND customer_id=?',(cid,)).fetchone()
        return ({'customerId':row['customer_id'],'customerChannel':row['channel'],'recipientInfo':row['address'],
                 'product':row['product'],'repairUnitId':row['unit_id'],'orderCount':row['order_count']} if row else None)
    if mode!='list': raise ValueError('查询类型无效')
    where='position=1 AND order_count>=2';args=[]
    q=query.get('q',[''])[0].strip()
    if q:
        where+=' AND (instr(lower(customer_id),lower(?))>0 OR instr(lower(address),lower(?))>0)';args=[q,q]
    total=conn.execute(base+'SELECT count(*) FROM ranked WHERE '+where,args).fetchone()[0]
    page=min(page,max(1,(total+size-1)//size))
    rows=conn.execute(base+'SELECT customer_id,address,order_count FROM ranked WHERE '+where+' ORDER BY save_seq DESC LIMIT ? OFFSET ?',(*args,size,(page-1)*size)).fetchall()
    return {'items':[{'customerId':x['customer_id'],'recipientInfo':x['address'],'orderCount':x['order_count']} for x in rows],'total':total,'page':page}
