"""Carry existing service readers' progress into a durable per-order team cursor."""
from alembic import op
from modules.repair.order_messages import ADVANCE_SERVICE_READ, BACKFILL_SERVICE_READS

revision='20261125_15'
down_revision='20261125_14'
branch_labels=None
depends_on=None


def upgrade():
    op.execute('LOCK TABLE order_message_reads IN SHARE ROW EXCLUSIVE MODE')
    op.execute('ALTER TABLE order_update_counts ADD COLUMN IF NOT EXISTS service_message_seen INTEGER NOT NULL DEFAULT 0')
    op.execute(BACKFILL_SERVICE_READS)
    # Advance the team cursor in the same transaction, including receipts written
    # by an older worker during a rolling restart.
    op.execute(f"""CREATE FUNCTION advance_service_message_read() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.seen_count>0 AND EXISTS (SELECT 1 FROM users WHERE id=NEW.user_id AND role='service')
               AND NEW.seen_count>COALESCE((SELECT service_message_seen FROM order_update_counts WHERE order_id=NEW.order_id),0) THEN
                {ADVANCE_SERVICE_READ};
            END IF;
            RETURN NULL;
        END $$""")
    op.execute("""CREATE TRIGGER service_message_read AFTER INSERT OR UPDATE OF seen_count
        ON order_message_reads FOR EACH ROW EXECUTE FUNCTION advance_service_message_read()""")


def downgrade():
    raise RuntimeError('Restore a verified backup to recover individual message receipts')
