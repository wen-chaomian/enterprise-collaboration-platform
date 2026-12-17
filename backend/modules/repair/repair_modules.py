"""Module permissions for internal repair and supplier accounts."""
import json
from urllib.parse import parse_qs

DEFAULT_MODULES = ('repair', 'returns', 'history')
MODULES = (*DEFAULT_MODULES, 'production', 'knowledge')

def assigned(user):
    raw = dict(user).get('repair_modules')
    modules = list(DEFAULT_MODULES) if raw is None else json.loads(raw)
    return [m for m in modules if m!='knowledge' or user['role']=='repair']

def require(user, kind, write=False):
    if user['role'] not in ('repair', 'supplier'): return
    modules = assigned(user)
    allowed = kind in modules
    if kind == 'returns' and not write:
        allowed = allowed or ('history' in modules and 'repair' not in modules)
    if not allowed: raise PermissionError('管理员未分配此维修端模块的使用权限')

def check(user, path, method, query=''):
    if user['role'] not in ('repair', 'supplier'): return
    kind = None
    write = method != 'GET'
    if path == '/api/orders' or path.startswith('/api/orders/') or path == '/api/service-users': kind = 'repair'
    elif path.startswith('/api/return-'): kind = 'returns'
    elif path == '/api/fault-videos': kind = 'repair'
    elif path == '/api/attachment':
        kind = {'orders':'repair', 'return_orders':'returns'}.get(parse_qs(query).get('kind',[''])[0])
    if kind:
        # Reading acknowledgments do not permit business mutations.
        if path.endswith(('/messages/read','/updates/read')): write=False
        require(user, kind, write)
