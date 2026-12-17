"""Move contract business data into independent customer-service accounts.

Keep the shared source tables as a migration snapshot; never overwrite AI config.
"""
import json
from alembic import op
from sqlalchemy import text
revision='20261116_10'
down_revision='20261116_09'
branch_labels=None
depends_on=None

def upgrade():
    from modules.contracts.accounts import provision
    conn=op.get_bind()
    op.execute("ALTER TABLE users ALTER COLUMN service_modules SET DEFAULT '[\"repair\",\"offline\",\"returns\",\"billing\",\"contracts\"]'")
    users=conn.execute(text("SELECT id,service_modules FROM users WHERE role='service' ORDER BY id")).mappings().all()
    for user in users:
        provision(conn,user['id'],copy_existing=True)
        # Contract access replaces the previous service-only standalone entrance.
        # Preserve every explicit old allocation, including optional statistics.
        if user['service_modules'] is not None:
            modules=json.loads(user['service_modules'])
            if 'contracts' not in modules:modules.append('contracts')
            conn.execute(text('UPDATE users SET service_modules=:m WHERE id=:id'),dict(m=json.dumps(modules),id=user['id']))

def downgrade():
    raise RuntimeError('Restore the verified backup; independent account data must not be merged')
