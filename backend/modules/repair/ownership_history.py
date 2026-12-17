"""Once-only repair owner reconciliation. Call inside the caller's read or write transaction."""
import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from modules.repair.ownership import OWNER_KEYS, owner_fields

MARKER = 'repair_owner_from_service_history_v1'
SERVICE_EVENTS = (
    '客服预录', '客服内部预登记', '客服登记其他供应商订单', '客服补填快递单号',
    '客服预登记资料已关联', '客服通过快递单号匹配原工单并补充资料', '客服已补录客户地址',
    '客服确认', '客服已确认', '客服已寄往', '客服完善费用与发票', '客服补录收款资料',
    '客服改为其他供应商', '客服将其他供应商订单', '客服更新故障详情',
)
ANCILLARY = ('客服标记', '客服加急置顶', '客服取消加急', '客服添加内部备注', '客服新增内部备注')


class Actors:
    def __init__(self, conn):
        self.users = {row['id']: dict(row) for row in conn.execute('SELECT id,account,name,role FROM users')}
        self.accounts = defaultdict(set)
        self.names = defaultdict(set)
        def index(user, ident):
            if user.get('account'):
                self.accounts[user['account']].add(ident)
            if user.get('name'):
                self.names[user['name']].add(ident)
        for alias in conn.execute('SELECT account,user_id FROM account_history'):
            self.accounts[alias['account']].add(alias['user_id'])
        for ident, user in self.users.items():
            index(user, ident)
        # Include renamed/deleted users so a recycled login or display name cannot claim old work.
        rows = conn.execute("SELECT target_id,before_json,after_json FROM configuration_audit WHERE category='users'")
        for row in rows:
            if str(row['target_id']).isdigit():
                for key in ('before_json', 'after_json'):
                    try:
                        record = json.loads(row[key] or '{}')
                    except (ValueError, TypeError):
                        continue
                    if isinstance(record, dict):
                        index(record, int(row['target_id']))

    def resolve(self, event):
        if event.get('operatorId') is not None:
            return self.users.get(event['operatorId'])
        account = event.get('operatorAccount') or event.get('account')
        candidates = self.accounts.get(account, set()) if account else self.names.get(event.get('operator'), set())
        return self.users.get(next(iter(candidates))) if len(candidates) == 1 else None


def latest_actor(row, actors):
    latest = []
    billing = json.loads(row['billing_audit'] or '[]')
    # Legacy billing saves emitted both a log and an audit even for unchanged input.
    billing_keys = {(e.get('time'), e.get('account')) for e in billing}
    for column in ('logs', 'billing_audit', 'service_messages'):
        events = billing if column == 'billing_audit' else json.loads(row[column] or '[]')
        stream = []
        for seq, event in enumerate(events):
            actor = actors.resolve(event)
            role = event.get('operatorRole') or event.get('role') or (actor and actor['role'])
            decision = event.get('ownership')
            if decision == 'unchanged':
                continue
            reason = '费用与发票' if column == 'billing_audit' else '客服与维修沟通'
            if column == 'logs':
                text = str(event.get('text') or '')
                if text.startswith(ANCILLARY) or '内部备注' in text:
                    if not decision:
                        continue
                if not decision and text == '客服完善费用与发票' and (event.get('time'), event.get('operatorAccount')) in billing_keys:
                    continue
                if not decision and not text.startswith(SERVICE_EVENTS) and role != 'admin':
                    possible_edit = text.startswith(('客服', '资料已更新', '售后信息更新')) or '客服更新故障详情' in text
                    if (role != 'service' and not possible_edit) or text.startswith('本地演示'):
                        continue
                    # Unspecific historical saves contain no reliable before/after values.
                    actor = None
                reason = '维修单办理记录'
            elif column == 'service_messages':
                if event.get('role') != 'service' or not str(event.get('text') or '').strip():
                    continue
            elif event.get('before') == event.get('after'):
                continue
            if role in ('repair', 'supplier') and decision != 'assigned':
                continue
            ident = actor['id'] if actor and actor['role'] == 'service' and decision != 'assigned' and role != 'admin' else None
            try:
                stamp = datetime.fromisoformat(event['time'])
                if stamp.tzinfo:
                    stamp = stamp.astimezone(timezone(timedelta(hours=8))).replace(tzinfo=None)
            except (ValueError, TypeError, KeyError):
                return None, '历史时间不明确'
            stream.append((stamp, seq, ident, reason))
        if stream:
            latest.append(max(stream))
    if not latest:
        return None, '无有效客服办理记录'
    stamp = max(entry[0] for entry in latest)
    winners = [entry for entry in latest if entry[0] == stamp]
    ids = {entry[2] for entry in winners}
    if len(ids) != 1 or None in ids:
        return None, '经办人无法唯一确认或有管理员操作'
    return actors.users[ids.pop()], winners[0][3]


def reconcile(conn, *, apply=False):
    report = {'scanned': 0, 'consistent': 0, 'skipped': 0, 'changes': []}
    if conn.execute('SELECT value FROM system_settings WHERE key=?', (MARKER,)).fetchone():
        return {**report, 'already_done': True}
    actors = Actors(conn)
    cursor = ''
    while True:
        rows = conn.execute("""SELECT id,tracking_no,owner_service,owner_service_account,owner_service_user_id,
                    logs,billing_audit,service_messages FROM orders WHERE id>? AND coalesce(deleted_at,'')=''
                    AND coalesce(merged_into,'')='' ORDER BY id LIMIT 16""", (cursor,)).fetchall()
        if not rows:
            break
        for row in rows:
            cursor = row['id']
            report['scanned'] += 1
            try:
                actor, reason = latest_actor(row, actors)
            except (ValueError, TypeError, KeyError, AttributeError):
                actor = None  # Malformed legacy history cannot establish a new owner.
            if not actor:
                report['skipped'] += 1
                continue
            fields = owner_fields(actor)
            if all(row[k] == fields[k] for k in OWNER_KEYS):
                report['consistent'] += 1
                continue
            report['changes'].append({'order': row['tracking_no'], 'old': row['owner_service_account'] or row['owner_service'],
                                      'new': actor['account'], 'reason': reason})
            if apply:
                conn.execute('UPDATE orders SET owner_service=?,owner_service_account=?,owner_service_user_id=? WHERE id=?',
                             (*fields.values(), cursor))
    if apply:
        conn.execute('INSERT INTO system_settings(key,value) VALUES(?,?)', (MARKER, str(len(report['changes']))))
    return report
