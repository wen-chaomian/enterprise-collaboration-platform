"""Visibility and lifetime of audited read projections. Other responses remain private."""
from urllib.parse import parse_qs, urlsplit

SCOPES = {
    'orders':'repair', 'orders/page':'repair', 'orders/billing-list':'billing',
    'return-orders':'returns', 'return-config':'returns', 'repair-customers':'customers',
    'offline-orders':'offline', 'offline-customers':'offline', 'offline-master-data':'offline',
    'service-users':'repair', 'payment-requests':'payments', 'refunds':'payments',
    'payment-master-data':'units', 'settings/payment':'billing',
    'finance-tasks':'tasks', 'finance-tasks/options':'tasks', 'finance-weekly':'weekly',
    'purchase-weekly':'purchase_weekly','research-projects':'projects','research-projects/owners':'projects',
    'work-records':'production','work-records/options':'production',
    'purchase-records':'issues','purchase-records/suppliers':'issues',
    'job-guides':'job-guides','job-guides/contacts':'job-guides','workspace-notes':'memos',
    'directory':'admin','admin/catalog':'admin','admin/users':'admin','admin/overview':'admin',
    'workspace-config':'admin','update-logs':'logs','admin/update-logs':'admin',
    'boss-orders/repairs':'repair_orders','boss-orders/offline':'offline_orders','boss-orders/returns':'return_orders',
}
for module in ('repair_orders','offline_orders','return_orders'):
    SCOPES['finance-orders/'+module]=module
for module in ('knowledge-library','service-knowledge','research-knowledge'):
    SCOPES[module]=SCOPES[module+'/categories']='knowledge-library'

def scope_for(path):
    return SCOPES.get((path or '').removeprefix('/api/'))

def view_uses(scope,path):
    kind=scope_for(path)
    if kind==scope:return True
    if scope=='admin':return kind in ('admin','job-guides')
    related={
        'repair':('admin','returns'), 'customers':('admin',), 'billing':('repair','admin'),
        'statistics':('repair','offline','returns'), 'offline':('admin',),
        'payments':('units',), 'changes':('issues',), 'supplier_changes':('production',),
    }
    if path=='/api/return-orders' and scope=='repair':return False
    return kind in related.get(scope,())


def lifetime(path):
    scope=scope_for(path)
    if scope in ('job-guides','logs','knowledge-library','units') or path in (
        '/api/service-users','/api/return-config','/api/settings/payment','/api/offline-master-data','/api/admin/catalog','/api/workspace-config'):
        return 1800
    if scope in ('admin','weekly','purchase_weekly'):return 300
    if scope in ('tasks','projects','production','issues','customers','memos'):return 120
    return 60

def audience(path,user,query):
    """User-specific flags are checked before reusing an authorized projection."""
    role=user.get('role')
    if role=='service':
        if path in ('/api/return-orders','/api/repair-customers','/api/service-users','/api/settings/payment'):
            from modules.repair import service_modules
            if path=='/api/repair-customers':service_modules.require(user,('repair',))
            return role
        if path=='/api/return-config':return [role,user['allowed_units']]
        if path=='/api/offline-master-data':
            return [role,*[user.get(k) for k in ('brand_ids','source_mode','source_ids','company_mode','company_ids')]]
    if role in ('repair','supplier') and path=='/api/return-orders' and user.get('supplier_id'):
        return [role,user['supplier_id']]
    if role in ('finance','tax') and path in ('/api/finance-orders/repair_orders','/api/finance-orders/offline_orders','/api/finance-orders/return_orders'):
        from modules.work.finance_tasks import require
        require(user,scope_for(path))
        return 'finance-order-reader'
    if role=='boss' and path.startswith('/api/boss-orders/'):return role
    if path=='/api/payment-master-data' and role in ('finance','admin','cashier','purchase'):
        from modules.work.finance_tasks import assigned
        if role!='finance' or set(assigned(user)).intersection(('payments','units')):return role
    if path in ('/api/refunds','/api/payment-requests') and role in ('finance','cashier','admin'):
        if 'pageSize' not in parse_qs(urlsplit(query).query):return role
    if path.startswith('/api/research-projects') and role=='research':
        from modules.research.research_workspace import require
        require(user,'projects')
        return role
    if scope_for(path)=='knowledge-library':
        from core.refresh_scopes import authorize
        authorize(user,'knowledge-library')
        return role
    if scope_for(path)=='job-guides':
        return [role,user.get('job_guide_enabled'),user.get('job_guide_edit')]
    return user

