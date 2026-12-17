from core.database import table_info
"""Authenticated references keep inline image/PDF bytes out of list responses."""
import hashlib
import json
from urllib.parse import urlencode, urlparse, parse_qs

PREFIX='/api/attachment?'
KINDS={'orders','offline_orders','payment_requests','refunds','return_orders'}


def compact(value, kind, ident, path=()):
    if isinstance(value, dict):
        return {k:compact(v,kind,ident,path+(k,)) for k,v in value.items()}
    if isinstance(value,list):
        return [compact(v,kind,ident,path+(i,)) for i,v in enumerate(value)]
    if isinstance(value,str) and value.startswith(('[','{')) and ('data:image/' in value or 'data:application/pdf;' in value):
        try: return json.dumps(compact(json.loads(value),kind,ident,path),ensure_ascii=False)
        except (ValueError,TypeError): pass
    if isinstance(value,str) and value.startswith(('data:image/','data:application/pdf;')):
        return PREFIX+urlencode({'kind':kind,'id':ident,'path':json.dumps(path,separators=(',',':')),'digest':hashlib.sha256(value.encode()).hexdigest()})
    return value


def resolve(reference, lookup):
    if not reference.startswith(PREFIX): raise ValueError('附件引用无效')
    q=parse_qs(urlparse(reference).query)
    kind=q.get('kind',[''])[0];ident=q.get('id',[''])[0]
    if kind not in KINDS or not ident: raise ValueError('附件引用无效')
    path=json.loads(q.get('path',['[]'])[0])
    if not isinstance(path,list) or not 1<=len(path)<=16: raise ValueError('附件引用无效')
    value=lookup(kind,ident)
    try:
        for part in path:
            if isinstance(value,str) and value.startswith(('[','{')): value=json.loads(value)
            if isinstance(value,dict) and isinstance(part,str): value=value[part]
            elif isinstance(value,list) and type(part) is int and 0<=part<len(value): value=value[part]
            else: raise KeyError()
    except (KeyError,IndexError,TypeError): raise ValueError('附件已变化，请重新打开记录')
    if not isinstance(value,str) or not value.startswith(('data:image/','data:application/pdf;')):
        raise ValueError('附件不存在')
    if hashlib.sha256(value.encode()).hexdigest()!=q.get('digest',[''])[0]:
        raise ValueError('附件已变化，请重新打开记录')
    return value


def expand(value,lookup):
    if isinstance(value,dict): return {k:expand(v,lookup) for k,v in value.items()}
    if isinstance(value,list): return [expand(v,lookup) for v in value]
    if isinstance(value,str) and value.startswith(PREFIX): return resolve(value,lookup)
    return value


def preview_row(conn, kind, ident, reference):
    """Read only the requested order image, retaining every authorization field.

    JSON extraction happens in SQLite: other image bytes never reach Python or
    order_public's version hashing. The normal public projection still strips
    private fields before resolve() checks the reference and digest.
    """
    if kind != 'orders':
        return None
    query = parse_qs(urlparse(reference).query)
    if query.get('preview') != ['1'] or query.get('kind') != [kind] or query.get('id') != [ident]:
        return None
    path = json.loads(query.get('path', ['[]'])[0])
    columns = {'images':'images', 'faultImages':'fault_images', 'chargeProofImages':'charge_proof_images',
               'billingRecord':'billing_record'}
    if not isinstance(path,list) or len(path)<2 or not isinstance(path[0],str) or path[0] not in columns:
        return None
    tail=path[1:]
    if any(not isinstance(key,str) and (type(key) is not int or not 0<=key<10000) for key in tail):
        return None
    json_path='$'+''.join('['+str(key)+']' if type(key) is int else '.'+json.dumps(key) for key in tail)
    names=[r[1] for r in table_info(conn, 'orders')]
    blanks={'images':'[]','fault_images':'[]','charge_proof_images':'[]','billing_record':'{}','billing_audit':'[]','repair_audit':'[]'}
    projection=','.join(("'"+blanks[name]+"' AS "+name) if name in blanks else name for name in names)
    row=conn.execute('SELECT '+projection+',json_extract('+columns[path[0]]+',?) AS preview_value FROM orders WHERE id=?',(json_path,ident)).fetchone()
    if row is None:return None
    record=dict(row);value=record.pop('preview_value')
    if not isinstance(value,str):return None
    for key in reversed(tail):
        if type(key) is int:
            parent=[None]*(key+1);parent[key]=value;value=parent
        else:value={key:value}
    record[columns[path[0]]]=json.dumps(value,ensure_ascii=False)
    return record
