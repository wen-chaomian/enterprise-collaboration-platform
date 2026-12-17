"""Service-team message receipts and individual document/repair-side receipts."""
import hashlib
import json


# Old receipts identify the reader. Only service-side readers contribute to
# the shared cursor; other roles read a different side of the conversation.
BACKFILL_SERVICE_READS = '''
    INSERT INTO order_update_counts(order_id, service_message_seen)
    SELECT m.order_id, MAX(m.seen_count) FROM order_message_reads m
    JOIN users u ON u.id=m.user_id JOIN orders o ON o.id=m.order_id
    WHERE u.role='service' AND m.seen_count>0 GROUP BY m.order_id
    ON CONFLICT(order_id) DO UPDATE SET service_message_seen=excluded.service_message_seen
    WHERE order_update_counts.service_message_seen < excluded.service_message_seen
'''


ADVANCE_SERVICE_READ = '''
    INSERT INTO order_update_counts(order_id,service_message_seen) VALUES(NEW.order_id,NEW.seen_count)
    ON CONFLICT(order_id) DO UPDATE SET service_message_seen=excluded.service_message_seen
    WHERE order_update_counts.service_message_seen < excluded.service_message_seen
'''


def initialize(conn):
    columns={r['name'] for r in conn.execute('PRAGMA table_info(orders)')}
    for key,sql in {'inspection_items':"TEXT NOT NULL DEFAULT '[]'",'repair_plan':"TEXT NOT NULL DEFAULT ''",'repair_plan_at':"TEXT NOT NULL DEFAULT ''",'repair_plan_revision':'INTEGER NOT NULL DEFAULT 0'}.items():
        if key not in columns: conn.execute(f'ALTER TABLE orders ADD COLUMN {key} {sql}')
    conn.execute('''CREATE TABLE IF NOT EXISTS order_message_reads(
        order_id TEXT NOT NULL, user_id INTEGER NOT NULL, seen_count INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY(order_id,user_id))''')
    columns={r['name'] for r in conn.execute('PRAGMA table_info(order_message_reads)')}
    if 'plan_seen_revision' not in columns:
        conn.execute('ALTER TABLE order_message_reads ADD COLUMN plan_seen_revision INTEGER NOT NULL DEFAULT 0')
    if 'update_seen_count' not in columns:
        conn.execute('ALTER TABLE order_message_reads ADD COLUMN update_seen_count INTEGER NOT NULL DEFAULT 0')
    conn.execute('CREATE TABLE IF NOT EXISTS order_update_counts(order_id TEXT PRIMARY KEY, service_count INTEGER NOT NULL DEFAULT 0, repair_count INTEGER NOT NULL DEFAULT 0)')
    if 'service_message_seen' not in {r['name'] for r in conn.execute('PRAGMA table_info(order_update_counts)')}:
        conn.execute('ALTER TABLE order_update_counts ADD COLUMN service_message_seen INTEGER NOT NULL DEFAULT 0')
        conn.execute(BACKFILL_SERVICE_READS)
    for event in ('INSERT','UPDATE OF seen_count'):
        trigger='service_message_read_'+event.split()[0].lower()
        conn.execute(f"""CREATE TRIGGER IF NOT EXISTS {trigger} AFTER {event} ON order_message_reads
            WHEN NEW.seen_count>0 AND EXISTS (SELECT 1 FROM users WHERE id=NEW.user_id AND role='service')
             AND NEW.seen_count>COALESCE((SELECT service_message_seen FROM order_update_counts WHERE order_id=NEW.order_id),0)
            BEGIN {ADVANCE_SERVICE_READ}; END""")
    conn.execute('CREATE TRIGGER IF NOT EXISTS delete_order_update_counts AFTER DELETE ON orders BEGIN DELETE FROM order_update_counts WHERE order_id=OLD.id; END')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_message_reads_user ON order_message_reads(user_id)')
    conn.execute('''CREATE TRIGGER IF NOT EXISTS delete_order_message_reads AFTER DELETE ON orders
        BEGIN DELETE FROM order_message_reads WHERE order_id=OLD.id; END''')


def reads(conn, account):
    return {r['id']:dict(r) for r in conn.execute(
        "SELECT o.id, o.repair_plan_revision AS plan_revision, COALESCE(m.plan_seen_revision,0) AS plan_seen, CASE WHEN u.role='service' THEN COALESCE(c.service_message_seen,0) ELSE COALESCE(m.seen_count,0) END AS messages, COALESCE(m.update_seen_count,0) AS seen_updates, COALESCE(c.service_count,0) AS service_count, COALESCE(c.repair_count,0) AS repair_count FROM orders o LEFT JOIN order_update_counts c ON c.order_id=o.id LEFT JOIN users u ON u.account=? LEFT JOIN order_message_reads m ON m.order_id=o.id AND m.user_id=u.id", (account,))}


def record_update(conn, before, after, user):
    # Creating an order, reading it or sending only a message is not a document edit.
    ignored={'id','row_revision','updated_at','created_at','logs','repair_audit','billing_audit',
             'repair_revision','repair_seen_revision','service_messages','repair_note',
             'service_private_note','service_private_notes','urgent','urgent_at','urgent_by',
             'merged_into','linked_drafts'}
    if user['role'] == 'service':
        ignored.update(('owner_service','owner_service_account','owner_service_user_id'))
    if not before or before['status']==-1 or not any(before[k]!=after[k] for k in before.keys() if k not in ignored): return
    role=user['role']
    if role not in ('service','repair','supplier','admin'): return
    service=int(role in ('service','admin'));repair=int(role in ('repair','supplier','admin'))
    conn.execute('INSERT INTO order_update_counts(order_id,service_count,repair_count) VALUES(?,?,?) ON CONFLICT(order_id) DO UPDATE SET service_count=order_update_counts.service_count+excluded.service_count,repair_count=order_update_counts.repair_count+excluded.repair_count', (after['id'],service,repair))


def update_summary(role, state):
    count=state.get('repair_count',0) if role=='service' else state.get('service_count',0) if role in ('repair','supplier') else 0
    return {'updateReadCount':count,'hasUnreadUpdate':count>state.get('seen_updates',0),'repairPlanRevision':state.get('plan_revision',0),'repairPlanUnread':role in ('repair','supplier') and state.get('plan_revision',0)>state.get('plan_seen',0)}


def digest(messages):
    return hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def is_communication(message):
    # Old correction saves inserted this placeholder even when the text box was empty.
    return isinstance(message,dict) and bool(str(message.get('text') or '').strip()) and not (
        message.get('correction') and message.get('text')=='已清空本次维修沟通记录')


def summary(messages, role, seen=0):
    opposite = ('repair','supplier') if role=='service' else ('service',) if role in ('repair','supplier') else ()
    incoming=[m for m in messages[max(0,seen):] if is_communication(m) and m.get('role') in opposite]
    return {'unreadMessageCount':len(incoming), 'messageReadCount':len(messages),
            'messageReadDigest':digest(messages), 'latestCommunication':next((m for m in reversed(messages) if is_communication(m) and m.get('role') in opposite),None)}


def mark_read(conn, user, row, payload):
    messages=json.loads(row['service_messages'] or '[]')
    count=payload.get('count')
    if type(count) is not int or not 0<=count<=len(messages) or payload.get('digest')!=digest(messages[:count]):
        raise ValueError('沟通内容已变化，请重新打开完整档案')
    update_state=reads(conn,user['account']).get(row['id'],{})
    latest_update=update_summary(user['role'],update_state)['updateReadCount']
    update_count=payload.get('updateCount',0)
    if type(update_count) is not int or not 0<=update_count<=latest_update: raise ValueError('资料更新版本不正确，请重新打开订单')
    plan_revision=payload.get('planRevision',0) if user['role'] in ('repair','supplier') else 0
    if type(plan_revision) is not int or not 0<=plan_revision<=row['repair_plan_revision']: raise ValueError('维修方案版本不正确，请重新打开订单')
    previous=conn.execute('SELECT seen_count,update_seen_count,plan_seen_revision FROM order_message_reads WHERE order_id=? AND user_id=?', (row['id'],user['id'])).fetchone()
    personal_seen=max(previous[0] if previous else 0,count)
    message_seen=max(personal_seen,update_state.get('messages',0))
    update_seen=max(previous[1] if previous else 0,update_count)
    plan_seen=max(previous[2] if previous else 0,plan_revision)
    if (personal_seen,update_seen,plan_seen)!=tuple(previous or (0,0,0)):
        conn.execute('INSERT INTO order_message_reads(order_id,user_id,seen_count,update_seen_count,plan_seen_revision) VALUES(?,?,?,?,?) ON CONFLICT(order_id,user_id) DO UPDATE SET seen_count=excluded.seen_count,update_seen_count=excluded.update_seen_count,plan_seen_revision=excluded.plan_seen_revision', (row['id'],user['id'],personal_seen,update_seen,plan_seen))
        conn.execute('INSERT INTO sync_counters(scope,revision) VALUES(?,1) ON CONFLICT(scope) DO UPDATE SET revision=sync_counters.revision+1', ('message-read:'+str(user['id']),))
    return {**summary(messages,user['role'],message_seen),**update_summary(user['role'],{**update_state,'seen_updates':update_seen,'plan_seen':plan_seen})}
