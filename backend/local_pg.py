"""Local PyCharm project settings. Only a loopback PostgreSQL connection is allowed."""
import os
from pathlib import Path
from urllib.parse import quote

def configure():
    secret = Path(__file__).resolve().parents[1] / '.local' / 'pg_password'
    password = secret.read_text().strip()
    if not password:
        raise RuntimeError('缺少本地 PostgreSQL 密码')
    os.environ.update(
        PLATFORM_DATABASE_URL=f'postgresql+psycopg://after_sales:{quote(password, safe="")}@127.0.0.1:5432/after_sales',
        PLATFORM_REDIS_URL='', AFTER_SALES_HOST='127.0.0.1', AFTER_SALES_PORT='8801',
        AI_PROVIDER='mock', AFTER_SALES_CORS_ORIGIN='http://127.0.0.1:8801')
