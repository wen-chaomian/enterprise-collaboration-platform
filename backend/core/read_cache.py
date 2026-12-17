"""Bounded Redis JSON read cache and short-lived coordination.

Authorization always reads the database before a cache hit. A transactional DB stamp
is checked on every lookup, including after Redis outages. Keys include database,
actor/permission fingerprint, exact query and deployment version. Only successful
JSON reads on an explicit allowlist are cached; exports/media/login stay uncached.
"""
import hashlib
import json
import logging
import os
import re
import threading
import time
import uuid
from core import cache_policy
from collections import Counter
from contextvars import ContextVar

_collected_projections=ContextVar("cache_read_dependencies",default=None)
from functools import lru_cache

log=logging.getLogger('platform.cache')
ORDERS=frozenset(('/api/orders','/api/orders/page','/api/orders/billing-list',
    '/api/offline-orders','/api/offline-customers','/api/return-orders','/api/return-config',
    '/api/repair-customers','/api/service-users','/api/offline-master-data',
    '/api/finance-orders/repair_orders','/api/finance-orders/return_orders','/api/finance-orders/offline_orders',
    '/api/finance-orders/repair-proofs','/api/finance-orders/return-archive',
    '/api/boss-orders/repairs','/api/boss-orders/offline','/api/boss-orders/returns', '/api/order-sync'))
EXTENDED=frozenset(('/api/payment-requests','/api/payment-master-data','/api/refunds','/api/settings/payment',
    '/api/work-records','/api/work-records/options','/api/finance-weekly','/api/finance-tasks','/api/finance-tasks/options',
    '/api/purchase-records','/api/purchase-records/suppliers','/api/purchase-weekly',
    '/api/knowledge-library','/api/knowledge-library/categories',
    '/api/service-knowledge','/api/service-knowledge/categories','/api/research-knowledge','/api/research-knowledge/categories',
    '/api/job-guides','/api/job-guides/contacts','/api/workspace-notes',
    '/api/research-projects','/api/research-projects/owners','/api/workspace-config',
    '/api/admin/catalog','/api/admin/users','/api/admin/overview','/api/directory','/api/update-logs','/api/admin/update-logs'))
REPLAY_ROUTES=frozenset(('/api/orders','/api/offline-orders','/api/return-orders','/api/payment-requests'))
UNLOCK="if redis.call('get',KEYS[1]) == ARGV[1] then return redis.call('del',KEYS[1]) else return 0 end"


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,default=str,separators=(',',':')).encode()).hexdigest()


def allowed(path):
    return (path in ORDERS or (os.environ.get('PLATFORM_CACHE_STAGE','all')=='all' and path in EXTENDED)
        or bool(re.fullmatch(r'/api/(orders|offline-orders|offline-customers|return-orders)/[^/]+',path))) and 'export' not in path


def namespace(core):
    identity=getattr(core,'DATABASE_URL','') or str(core.DB_PATH.resolve())
    return 'platform:v2:'+digest([identity,os.environ.get('PLATFORM_CACHE_VERSION','20261105')])[:24]


# Audited projections: keep other routes conservative until their dependencies
# have been checked. Permissions/settings remain dependencies for every projection.
BOSS_DEPENDENCIES = {
    '/api/boss-orders/repairs': ('orders',),
    '/api/boss-orders/returns': ('return_orders',),
    '/api/boss-orders/offline': ('offline_orders', 'offline_customers', 'company_entities'),
}


def dependency_tables(path):
    from core.refresh_scopes import TABLES
    special={
        '/api/offline-master-data':('company_entities','configuration_audit','product_brands','customer_sources'),
        '/api/return-config':('repair_units',), '/api/return-orders':('return_orders',),
        '/api/service-users':('users',),'/api/repair-customers':('orders','repair_customer_entries'),
        '/api/finance-orders/offline_orders':('offline_orders','offline_customers','company_entities','configuration_audit'),
    }
    if path=='/api/orders/page':
        special[path]=('orders','repair_units','repair_customer_entries','order_update_counts','@viewer-reads','@viewer-offline')
    tables=special.get(path) or BOSS_DEPENDENCIES.get(path) or TABLES.get(cache_policy.scope_for(path))
    if not tables or '*' in tables:return None
    return sorted(set((*tables,'users','system_settings')))


def stamp_rows(core,tables,user=None):
    with core.db() as conn:
        ordinary=[t for t in tables or () if not t.startswith('@')]
        sql='SELECT table_name,revision FROM cache_revisions'
        if tables:
            sql+=' WHERE table_name IN ('+','.join('?' for _ in ordinary)+')'
        if user and (not tables or '@viewer-reads' in tables):
            sql+=" UNION ALL SELECT CASE WHEN scope=? THEN '@viewer-reads' ELSE '@viewer-offline' END,CAST(revision AS TEXT) FROM sync_counters WHERE scope IN (?,?)"
            viewer=str(user['id'])
            ordinary.extend(('message-read:'+viewer,'message-read:'+viewer,'offline:'+viewer))
        return {r['table_name']:r['revision'] for r in conn.execute(sql,ordinary)}


def data_stamp(rows,tables):
    return digest([(t,rows.get(t,0)) for t in sorted(tables or [k for k in rows if not k.startswith('@')])])


def stamp(core,path=None,user=None):
    tables=dependency_tables(path)
    return data_stamp(stamp_rows(core,tables,user),tables)


def view_key(ctx,user):
    view=getattr(ctx,'headers',{}).get('X-Platform-View','')
    if not re.fullmatch(r'[a-zA-Z0-9_-]{12,96}',view):return None
    return namespace(ctx.services)+':view:'+digest([user['id'],view,ctx.headers.get('Authorization','')])


def remember(ctx,user,cache,path,key,revision,parents=()):
    if not cache_policy.scope_for(path):return
    view=view_key(ctx,user)
    if view:
        ttl=cache_policy.lifetime(path)
        cache.call('eval',REGISTER,1,view,path,json.dumps([key,revision,ttl,digest(dict(user)),day_partition(ctx.services,path),parents]),max(180,ttl*2))


GET_TOUCH="local v=redis.call('get',KEYS[1]); if v then redis.call('expire',KEYS[1],ARGV[1]) end; return v"

REGISTER="""redis.call('hset',KEYS[1],ARGV[1],ARGV[2])
return redis.call('expire',KEYS[1],math.max(tonumber(ARGV[3]),redis.call('ttl',KEYS[1])))"""


def renew_view(ctx,user,scope,known=None):
    view=view_key(ctx,user)
    cache=configured() if view else None
    if not cache or not cache.ready():return
    entries=cache.call('hgetall',view) or {}
    valid=[]
    identity=digest(dict(user))
    for raw,value in entries.items():
        path=raw.decode()
        # A separate logs watcher may run beside the active business module.
        if not cache_policy.view_uses(scope,path):continue
        entry=json.loads(value)
        key,revision,ttl,reader=entry[:4]
        if reader!=identity:continue
        if len(entry)>4 and entry[4]!=day_partition(ctx.services,path):continue
        valid.append((key,revision,ttl,dependency_tables(path)))
        if len(entry)>5:valid.extend(entry[5])
    if not valid:return
    tables=sorted({t for _,_,_,deps in valid for t in deps or ()}) if all(v[3] for v in valid) else None
    rows=known if known is not None and tables and all(t in known for t in tables) else stamp_rows(ctx.services,tables,user)
    for key,revision,ttl,deps in valid:
        if revision==data_stamp(rows,deps):
            cache.call('expire',key,ttl)
    cache.call('expire',view,max(180,max(v[2] for v in valid)*2))


class Cache:
    def __init__(self,url):
        import redis
        from redis.backoff import NoBackoff
        from redis.retry import Retry
        self.client=redis.Redis.from_url(url,socket_timeout=.15,socket_connect_timeout=.15,
            max_connections=32,retry=Retry(NoBackoff(),0))
        self.disabled_until=0
        self.metrics=Counter()
        self.metrics_lock=threading.Lock()

    def count(self,key):
        with self.metrics_lock: self.metrics[key]+=1

    def call(self,operation,*args,**kwargs):
        if time.monotonic()<self.disabled_until: return None
        try: return getattr(self.client,operation)(*args,**kwargs)
        except Exception:
            self.disabled_until=time.monotonic()+2
            self.count('redis_failures')
            log.warning('Redis unavailable; using database (retry in 2 seconds)')
            return None

    def ready(self):
        return time.monotonic()>=self.disabled_until

    def get(self,key,ttl=None):
        raw=self.call('eval',GET_TOUCH,1,key,ttl) if ttl else self.call('get',key)
        if raw is not None:
            try: return json.loads(raw)
            except (ValueError,TypeError): self.call('delete',key)
        return None

    def put(self,key,value,ttl=30):
        raw=json.dumps(value,ensure_ascii=False,separators=(',',':')).encode()
        # Attachments can contain large base64 payloads. Never let those fill Redis.
        if len(raw)<=2*1024*1024:
            self.call('set',key,raw,ex=ttl)
        else: self.count('oversize_bypass')

    def release(self,key,token): self.call('eval',UNLOCK,1,key,token)


@lru_cache(maxsize=4)
def client(url): return Cache(url)


def configured():
    url=os.environ.get('PLATFORM_REDIS_URL','').strip()
    if not url: return None
    try: return client(url)
    except (ImportError, ValueError):
        log.warning('Redis client/config unavailable; using database')
        return None


def projection_key(identity,revision,name,params):
    return 'platform:projection:v2:'+digest([identity,os.environ.get('PLATFORM_CACHE_VERSION',''),name,revision,params])


def projection(identity, revision, name, params, ttl, loader):
    """Cache a JSON business projection under its immutable committed generation."""
    cache=configured()
    if not cache or not cache.ready():return loader()
    key=projection_key(identity,revision,name,params)
    value=cache.get(key,ttl)
    if value is not None:return value
    token=uuid.uuid4().hex
    lock=key+':load'
    acquired=cache.call('set',lock,token,nx=True,ex=15)
    deadline=time.monotonic()+1.5
    while not acquired and cache.ready() and time.monotonic()<deadline:
        time.sleep(.015)
        value=cache.get(key,ttl)
        if value is not None:return value
        acquired=cache.call('set',lock,token,nx=True,ex=15)
    try:
        value=loader()
        if acquired:cache.put(key,value,ttl)
        return value
    finally:
        if acquired:cache.release(lock,token)


def table_projection(conn,tables,name,params,ttl,loader):
    if not getattr(conn,'url',None) or not configured():return loader()
    rows=list(conn.execute('SELECT table_name,revision FROM cache_revisions WHERE table_name IN ('+
              ','.join('?' for _ in tables)+') ORDER BY table_name',tables))
    if len(rows)!=len(tables):return loader()
    generation=[tuple(r) for r in rows]
    parents=_collected_projections.get()
    if parents is not None:
        key=projection_key(conn.url,generation,name,params)
        parents[key]=(key,digest(generation),ttl,sorted(tables))
    return projection(conn.url,generation,name,params,ttl,loader)


def day_partition(core,path):
    if path in ('/api/orders/page','/api/orders','/api/finance-weekly','/api/purchase-weekly') or path.startswith('/api/boss-orders/'):
        return core.beijing_now().date().isoformat() if hasattr(core,'beijing_now') else ''
    return ''


def read(ctx,load):
    cache=configured()
    if not cache or not cache.ready() or not allowed(ctx.route()): return load()
    user=ctx.require_user()  # Fresh session/role; do not cache authentication.
    try: revision=stamp(ctx.services, ctx.route(),user)
    except Exception:
        cache.count('schema_bypass')
        return load()
    path=ctx.route()
    actor=dict(user)
    audience=cache_policy.audience(path,actor,ctx.path)
    key=namespace(ctx.services)+':read:'+digest([ctx.path,audience,revision,day_partition(ctx.services,path)])
    ttl=cache_policy.lifetime(path)
    def deliver(value):
        data=value.get('payload',value)
        remember(ctx,user,cache,path,key,revision,value.get('parents',[]))
        if cache_policy.scope_for(path)=='knowledge-library':
            data={**data,'data':{**data['data'],'userId':user['id']}}
        return ctx.send_json(data)
    value=cache.get(key,ttl)
    if value is not None:
        cache.count('hit')
        return deliver(value)
    lock=key+':load'
    token=uuid.uuid4().hex
    acquired=cache.call('set',lock,token,nx=True,ex=15)
    if not acquired and cache.ready():
        until=time.monotonic()+1.5
        while time.monotonic()<until and cache.ready():
            time.sleep(.012)
            value=cache.get(key,ttl)
            if value is not None:
                # Do not deliver a coalesced response after permissions/data changed.
                if stamp(ctx.services, ctx.route(),user)==revision:
                    cache.count('coalesced')
                    return deliver(value)
                return load()
            acquired=cache.call('set',lock,token,nx=True,ex=15)
            if acquired: break
    cache.count('miss')
    send=ctx.send_json
    parents={}
    collected=_collected_projections.set(parents)
    def capture(data,status=200):
        if status==200 and isinstance(data,dict) and data.get('ok') is True and acquired:
            # A concurrent commit must never populate a new-generation cache with old data.
            try:
                if stamp(ctx.services,path,user)==revision:
                    stored=data
                    if cache_policy.scope_for(path)=='knowledge-library':
                        stored={**data,'data':{k:v for k,v in data['data'].items() if k!='userId'}}
                    dependencies=list(parents.values())
                    cache.put(key,{'payload':stored,'parents':dependencies},ttl)
                    remember(ctx,user,cache,path,key,revision,dependencies)
            except Exception: cache.count('store_bypass')
        return send(data,status)
    ctx.send_json=capture
    try: return load()
    finally:
        _collected_projections.reset(collected)
        ctx.send_json=send
        if acquired: cache.release(lock,token)


def write(ctx,load):
    # Redis only suppresses in-flight duplicates. Durable database receipts still
    # decide replay/conflicts, including when Redis fails or the lease expires.
    request_key=ctx.headers.get('Idempotency-Key','')
    cache=configured()
    if not cache or not cache.ready() or ctx.route() not in REPLAY_ROUTES or not re.fullmatch(r'[A-Za-z0-9_-]{16,100}',request_key):
        return load()
    user=ctx.require_user()
    key=namespace(ctx.services)+':submit:'+digest([user['id'],request_key])
    token=uuid.uuid4().hex
    acquired=cache.call('set',key,token,nx=True,ex=30)
    if not acquired and cache.ready():
        cache.count('duplicate_inflight')
        until=time.monotonic()+1.5
        while time.monotonic()<until and cache.ready():
            if not cache.call('exists',key): break
            time.sleep(.005)
        # Preserve durable replay semantics even after timeout or Redis failure.
        return load()
    try: return load()
    finally:
        if acquired: cache.release(key,token)
