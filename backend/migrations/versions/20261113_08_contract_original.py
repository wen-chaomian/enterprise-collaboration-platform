"""Original-compatible shared contract workbench; legacy data retained for backup."""
from alembic import op
from modules.contracts.storage import metadata
revision='20261113_08'
down_revision='20261113_07'
branch_labels=None
depends_on=None

def upgrade():
    metadata.create_all(op.get_bind().execution_options(schema_translate_map={'contract_private':None}))

def downgrade():
    raise RuntimeError('Use the verified pre-rebuild backup to restore the old module')
