"""First install only. Never infer a new installation from missing users or data."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 120000).hex()


def initial_admin():
    salt = secrets.token_hex(16)
    return dict(name='系统管理员', account='admin', role='admin', salt=salt,
                password_hash=password_hash('123456', salt),
                created_at=datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S'))


def upgrade_database(url, *, fresh_only=False):
    """Install an empty database atomically. Only explicit upgrades may migrate old databases."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from sqlalchemy.pool import NullPool

    engine = create_engine(url, poolclass=NullPool)
    if engine.dialect.name != 'postgresql':
        raise ValueError('需要 PostgreSQL 数据库')
    with engine.begin() as conn:
        # Serialize concurrent first starts, then recheck before creating anything.
        conn.execute(text('SELECT pg_advisory_xact_lock(7420191105)'))
        empty = conn.execute(text("""
            SELECT NOT EXISTS (
                SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
                  AND n.nspname NOT LIKE 'pg_%' AND c.relkind IN ('r','p','v','m','f','S')
            )
        """)).scalar_one()
        if not empty and fresh_only:
            if conn.execute(text("SELECT to_regclass('alembic_version')")).scalar_one() is None:
                raise RuntimeError('已有数据表但缺少版本记录，已停止自动初始化')
            return
        config = Config()
        config.set_main_option('script_location', str(Path(__file__).resolve().parents[1] / 'migrations'))
        config.attributes['connection'] = conn
        command.upgrade(config, 'head')
        if not empty:
            return
        uid = conn.execute(text("""
            INSERT INTO users (name, account, role, salt, password_hash, created_at, enabled, approved)
            VALUES (:name, :account, :role, :salt, :password_hash, :created_at, 1, 1)
            RETURNING id
        """), initial_admin()).scalar_one()
        # Reserve this login for its owner, just as MasterData.save_user does.
        conn.execute(text("INSERT INTO account_history(account,user_id) VALUES ('admin',:uid)"), {'uid': uid})
        conn.execute(text("INSERT INTO system_settings(key,value) VALUES ('business_config_revision',:rev)"),
                     {'rev': secrets.token_hex(16)})
