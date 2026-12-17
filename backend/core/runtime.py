#!/usr/bin/env python3
from decimal import Decimal
import hashlib, hmac, io, json, os, posixpath, re, secrets, sqlite3, threading, time, sys
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import quote, unquote, urlparse, parse_qs

from local_pg import configure as configure_local_postgres
configure_local_postgres()

# Imported through backend/app.py or the ASGI entry.
from shared import payment_export
from modules.payments import payment_units
from modules.payments import payment_workflow
from core import tracking_numbers
from core.bootstrap import password_hash
from shared import table_layouts
from modules.repair import service_order_pages
from modules.repair import service_modules
from modules.repair import repair_customers
from modules.repair import repair_modules
from modules.admin import admin_loading
from modules.work import finance_tasks
from modules.payments import finance_orders
from modules.work import finance_weekly
from modules.work import purchase_weekly
from modules.boss import boss_workspace
from modules.research import research_workspace
from modules.knowledge import service_knowledge
from modules.knowledge import knowledge_library
from modules.research import research_projects
from modules.purchase import purchase_records
from modules.guides import job_guides
from modules.memos import workspace_notes
from modules.work import work_records
from modules.repair.repair_unit_types import order_kind
from modules.repair import repair_unit_types
from core.master_data import MasterData, ACTIVE_ROLES
from shared import order_videos
from modules.returns import return_orders
from modules.admin import update_logs
from shared import attachments as media_attachments
from modules.repair import order_deletion
from modules.admin import data_backups
from shared import offline_export
from shared import repair_export
from shared import repair_workspace_export
from modules.repair import repair_drafts
from modules.repair import order_messages
from core import concurrency
from core import numeric_values
from shared import lazy_attachments
from shared import attachment_previews
from modules.offline.offline_orders import OfflineOrders
from types import SimpleNamespace

from modules.payments.presentation import invoice_state

ROOT = Path(__file__).resolve().parents[2]
FRONTEND_ROOT = ROOT / 'frontend'
DB_PATH = Path(os.environ.get('AFTER_SALES_DB', str(ROOT / 'data' / 'after_sales.db')))
HOST = os.environ.get('AFTER_SALES_HOST', '0.0.0.0')
PORT = int(os.environ.get('AFTER_SALES_PORT', '8801'))
CORS_ORIGIN = os.environ.get('AFTER_SALES_CORS_ORIGIN', '*')
WEB_APP_NAMES = frozenset({'admin', 'service', 'repair', 'finance', 'cashier', 'purchase', 'research', 'boss', 'tax', 'contract'})
web_apps_setting = os.environ.get('AFTER_SALES_WEB_APPS', 'all').strip()
WEB_APPS = WEB_APP_NAMES if web_apps_setting == 'all' else frozenset(x.strip() for x in web_apps_setting.split(',') if x.strip())
if not WEB_APPS or not WEB_APPS <= WEB_APP_NAMES:
    raise ValueError('AFTER_SALES_WEB_APPS 应为 all / admin,service,repair,finance,cashier,purchase,research,boss,tax,contract 中的逗号分隔列表')
SHARED_WEB_ASSETS = frozenset({
    'workspace-vue.js', 'workspace-vue.css', 'workspace-theme.css', 'platform-login.html',
    'workspace-navigation.css', 'knowledge-library.css', 'service-knowledge.css', 'workspace-notes.css', 'finance-orders.css', 'job-guides.css','research-workspace.css','workspace-compact.js', 'workspace-compact.css', 'record-choice.css', 'record-table.css', 'list-sort.js', 'purchase-records.js', 'purchase-records.css', 'finance-weekly.js', 'finance-weekly.css', 'finance-tasks.js', 'finance-tasks.css', 'repair-workspace-export.js', 'payment-workspace.css', 'ui-feedback.js', 'beijing-time.js', 'order-sync.js', 'order-videos.js', 'attachments.js', 'return-orders.js', 'return-orders.css', 'order-list.js', 'order-communication.js', 'order-list.css', 'list-pagination.js', 'repair-drafts.js', 'repair-order-delete.js', 'update-logs.js', 'update-logs.css'})
PAYMENT_ROLES = {'service', 'purchase', 'finance', 'cashier', 'admin'}

ORDER_EVENTS = threading.Condition()
DATA_BACKUPS = data_backups.Backups()

OrderConflict = concurrency.Conflict

def order_version(row):
    return concurrency.version(row)

def order_sync_revision(conn, user):
    from core.events import order_sync_revision as implementation
    return implementation(sys.modules[__name__], conn, user)

BEIJING_TZ = timezone(timedelta(hours=8))

def beijing_now(): return datetime.now(BEIJING_TZ)
def now(): return beijing_now().strftime('%Y-%m-%d %H:%M:%S')
def validate_optional_amount(value, **options):
    return numeric_values.amount(value, **options)

def validate_received_date(value):
    if value is None: return ''
    if not isinstance(value,str): raise ValueError('签收日期请填写文字')
    return value

def validate_purchase_date(value):
    if value is None or value == '': return ''
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError('购买日期格式应为 YYYY-MM-DD')
    try: day = datetime.strptime(value, '%Y-%m-%d').date()
    except ValueError: raise ValueError('购买日期不是有效日期')
    if day > beijing_now().date(): raise ValueError('购买日期不能晚于今天（北京时间）')
    return value

DATABASE_URL = os.environ.get('PLATFORM_DATABASE_URL', '').strip()

def db():
    if DATABASE_URL:
        from core.postgres import Connection
        return Connection(DATABASE_URL, ORDER_EVENTS)
    from core.database import connect
    return connect(DB_PATH, ORDER_EVENTS)
from core.values import json_load

master = MasterData(db, now, password_hash)

def init_db():
    from modules.repair.ownership_history import reconcile
    if DATABASE_URL:
        from core.postgres import check_schema
        check_schema(DATABASE_URL)
        with db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            repair_customers.backfill(conn)
            reconcile(conn, apply=True)
        return
    from core.schema import init_db as implementation
    implementation(sys.modules[__name__])
    with db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        reconcile(conn, apply=True)

def user_public(row): return master.user_public(row)

def repair_quote(row):
    from modules.repair.presentation import repair_quote as implementation
    return implementation(sys.modules[__name__], row)

def repair_cost(row):
    from modules.repair.presentation import repair_cost as implementation
    return implementation(sys.modules[__name__], row)

def supplier_receipt_time(row):
    from modules.repair.presentation import supplier_receipt_time as implementation
    return implementation(sys.modules[__name__], row)

def order_public(row, role=None, viewer_account='', message_reads=None):
    from modules.repair.presentation import order_public as implementation
    return implementation(sys.modules[__name__], row, role, viewer_account, message_reads)

from modules.payments.presentation import payment_public

from shared.attachment_validation import clean_attachments

def make_id(prefix):
    return prefix+secrets.token_hex(16)

offline = OfflineOrders(db, now, make_id, master, OrderConflict)
returns = return_orders.ReturnOrders(db, now, master)


from legacy.http_server import make_handler
Handler = make_handler(sys.modules[__name__])
if os.environ.get('PLATFORM_TEST_TRANSPORT') == 'asgi':
    from server_test_adapter import ASGITestServer as ThreadingHTTPServer
