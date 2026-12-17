"""Per-service-account module access, independent of order ownership."""
import json
from urllib.parse import urlparse, parse_qs

MODULES = ('repair', 'offline', 'returns', 'billing', 'statistics', 'knowledge', 'contracts')

DEFAULT_MODULES=('repair','offline','returns','billing','contracts')

def assigned(user):
    raw=dict(user).get('service_modules')
    return list(DEFAULT_MODULES) if raw is None else [key for key in json.loads(raw) if key in MODULES]

def require(user, modules):
    if user['role']=='service' and not set(assigned(user)).intersection(modules):
        raise PermissionError('管理员未分配此模块的使用权限')

def for_resource(kind):
    return {'orders':('repair','billing','statistics'), 'offline_orders':('offline',),
            'return_orders':('returns',), 'payment_requests':('payments',), 'refunds':('payments',)}.get(kind,())

def route_modules(path, method, query=''):
    if path in ('/api/orders/billing-list','/api/orders/billing-export'):return ('billing',)
    if path=='/api/attachment':
        return for_resource(parse_qs(query).get('kind',[''])[0])
    if path.startswith('/api/offline-'):return ('offline',)
    if path.startswith('/api/return-'):return ('returns',)
    if path.startswith(('/api/payment-', '/api/refunds')) or path=='/api/settings/payment':return ('payments',)
    if path=='/api/fault-videos':return ('repair',)
    if path=='/api/orders' or path.startswith('/api/orders/'):
        if method=='GET' or path.endswith('/repair-seen'):return ('repair','billing','statistics')
        if path.endswith('/billing'):return ('repair','billing')
        return ('repair',)
    return ()
