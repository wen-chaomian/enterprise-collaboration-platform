"""Small, paginated admin projections. Export and list share the same search scope."""
from urllib.parse import parse_qs
from shared import list_sort

def repair_ordering(conn,query):
    fields={"receivedDate":"received_date","trackingNo":"tracking_no","product":"product","ownerService":"owner_service","supplierName":"supplier_name","status":"status"}
    return "urgent DESC,CASE WHEN urgent=1 THEN urgent_at END DESC,"+list_sort.ordering(conn,parse_qs(query).get("sortRules",[""])[0],fields,("receivedDate",))


def repair_scope(query):
    q=parse_qs(query).get('q',[''])[0].strip()[:200]
    where="merged_into='' AND deleted_at=''"; args=[]
    if q:
        fields=('tracking_no','order_no','product','customer','customer_id','customer_channel','address','phone','owner_service','owner_service_account','supplier_name','supplier_id','erp_order_no','supplier_out_tracking','supplier_return_tracking','return_tracking_no','received_date','reason')
        where+=" AND instr(lower("+" || ' ' || ".join("COALESCE("+f+",'')" for f in fields)+"),lower(?))>0";args.append(q)
    return where,args

def repair_ids(conn,query):
    where,args=repair_scope(query)
    return [r['id'] for r in conn.execute('SELECT id FROM orders WHERE '+where+' ORDER BY '+repair_ordering(conn,query),args)]

def repair_page(app,user,query):
    if user['role']!='admin': raise PermissionError('仅管理员可以查看')
    params=parse_qs(query);page=max(1,int(params.get('page',['1'])[0]));size=100
    where,args=repair_scope(query)
    with app.db() as conn:
        conn.execute('BEGIN')
        total=conn.execute('SELECT count(*) FROM orders WHERE '+where,args).fetchone()[0]
        page=min(page,max(1,(total+size-1)//size))
        rows=conn.execute('SELECT id,row_revision,tracking_no,order_no,product,owner_service_account,owner_service,supplier_id,supplier_name,status,supplier_result,received_date FROM orders WHERE '+where+' ORDER BY '+repair_ordering(conn,query)+' LIMIT ? OFFSET ?',args+[size,(page-1)*size]).fetchall()
        items=[dict(id=r['id'],trackingNo=r['tracking_no'],orderNo=r['order_no'],product=r['product'],ownerServiceAccount=r['owner_service_account'],ownerService=r['owner_service'],supplierId=r['supplier_id'],supplierName=r['supplier_name'],status=r['status'],supplierResult=r['supplier_result'],receivedDate=r['received_date'],pendingTracking=r['status']==-1,version=app.order_version(r)) for r in rows]
    return dict(items=items,total=total,page=page,pageSize=size)

def stats(app,user):
    if user['role']!='admin': raise PermissionError('仅管理员可以查看')
    with app.db() as conn:
        conn.execute('BEGIN')
        users=conn.execute('SELECT count(*),coalesce(sum(CASE WHEN enabled!=0 THEN 1 ELSE 0 END),0) FROM users WHERE id NOT IN (SELECT user_id FROM retired_role_accounts)').fetchone()
        orders=conn.execute("SELECT count(*),coalesce(sum(CASE WHEN status NOT IN (4,11) THEN 1 ELSE 0 END),0) FROM orders WHERE merged_into='' AND deleted_at=''").fetchone()
    return dict(users=users[0],enabled=users[1],orders=orders[0],active=orders[1])
