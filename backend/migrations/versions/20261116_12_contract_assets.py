"""Store contract file bytes in account-scoped PostgreSQL tables."""
from alembic import op
from sqlalchemy import text
revision='20261116_12'
down_revision='20261116_11'
branch_labels=None
depends_on=None

def upgrade():
 from modules.contracts.storage import assets
 c=op.get_bind();previous=c.get_execution_options().get('schema_translate_map',{'contract_private':None})
 base=c.execute(text('SELECT current_schema()')).scalar_one()
 schemas=[base]+[r[0] for r in c.execute(text("SELECT nspname FROM pg_namespace WHERE nspname ~ '^contract_user_[0-9]+$'"))]
 try:
  for schema in schemas:assets.create(c.execution_options(schema_translate_map={'contract_private':schema}),checkfirst=True)
 finally:c.execution_options(schema_translate_map=previous)

def downgrade():raise RuntimeError('Restore a verified backup; contract files must be retained')
