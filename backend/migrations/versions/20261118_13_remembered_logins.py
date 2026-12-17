"""Device-specific remembered logins."""
from alembic import op
revision='20261118_13'
down_revision='20261116_12'
branch_labels=None
depends_on=None

def upgrade():
    from modules.accounts.device_login import TABLE_SQL
    op.execute(TABLE_SQL)

def downgrade():
    op.drop_table('remembered_logins')
