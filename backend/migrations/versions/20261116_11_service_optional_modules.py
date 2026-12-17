"""Reset existing service optional grants once; later admin grants are preserved."""
import json
from alembic import op
from sqlalchemy import text
revision='20261116_11'
down_revision='20261116_10'
branch_labels=None
depends_on=None

def upgrade():
    from modules.repair.service_modules import DEFAULT_MODULES
    conn=op.get_bind()
    for row in conn.execute(text("SELECT id,service_modules FROM users WHERE role='service'")).mappings().all():
        modules=json.loads(row['service_modules']) if row['service_modules'] is not None else list(DEFAULT_MODULES)
        modules=[key for key in modules if key not in ('statistics','knowledge')]
        conn.execute(text('UPDATE users SET service_modules=:modules,job_guide_enabled=0,job_guide_edit=0 WHERE id=:id'),dict(modules=json.dumps(modules),id=row['id']))

def downgrade():
    raise RuntimeError('Restore the saved permission snapshot to recover prior grants')
