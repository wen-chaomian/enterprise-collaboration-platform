"""Commit-only invalidation hints. One Redis subscriber per process/database.
Hints contain table names only; authorization and durable revisions decide reads.
"""
import hashlib,json,os,re,threading,time
from collections import defaultdict

_lock=threading.Lock()
_hubs={}
def identity(core):return getattr(core,'DATABASE_URL','') or str(core.DB_PATH.resolve())
def table(sql):
    match=re.match(r'\s*(?:INSERT(?:\s+OR\s+\w+)?\s+INTO|UPDATE|DELETE\s+FROM)\s+["`]?([a-zA-Z_][\w]*)',sql,re.I)
    return match.group(1) if match else None

class Hub:
    def __init__(self,key):
        self.channel='platform:changes:'+hashlib.sha256(key.encode()).hexdigest()[:24]
        self.versions=defaultdict(int);self.lock=threading.Lock();self.started=False;self.healthy=False;self.sequence=0
    def mark(self,tables):
        with self.lock:
            for name in tables:self.versions[name]+=1
            self.sequence+=1
    def stamp(self,tables):
        with self.lock:
            if '*' in tables:return (self.sequence,)
            return tuple(self.versions[t] for t in sorted(set(tables)|{'*'}))
    def start(self):
        with self.lock:
            if self.started or not os.environ.get('PLATFORM_REDIS_URL'):return
            self.started=True
        threading.Thread(target=self.listen,daemon=True,name='platform-redis-events').start()
    def listen(self):
        from core.read_cache import configured
        while True:
            sub=None
            try:
                cache=configured()
                if cache is None:time.sleep(2);continue
                sub=cache.client.pubsub(ignore_subscribe_messages=True)
                sub.subscribe(self.channel)
                self.healthy=True
                self.mark(['*']) # reconnect forces a durable reconciliation
                while True:
                    message=sub.get_message(timeout=.1)
                    if message:
                        value=json.loads(message['data'])
                        if isinstance(value,list):self.mark(x for x in value if isinstance(x,str))
            except Exception:self.healthy=False;time.sleep(2)
            finally:
                if sub:
                    try:sub.close()
                    except Exception:pass

def hub(key):
    with _lock:
        if key not in _hubs:_hubs[key]=Hub(key)
        result=_hubs[key]
    return result

def committed(key,tables):
    if not tables:return
    try:
        item=hub(key);item.mark(tables)
        from core.read_cache import configured
        cache=configured()
        if cache and cache.ready():cache.call('publish',item.channel,json.dumps(sorted(tables)))
    except Exception:pass # never turn a committed business write into a failure
