"""Keep the independently verified Creem order unique across attempts."""
from alembic import op
import sqlalchemy as sa

revision = "20261229_creem_order"
down_revision = "20261216_transfers"
branch_labels = depends_on = None


def upgrade():
    op.add_column("payment_attempts", sa.Column("provider_order_id", sa.String(100), nullable=True))
    op.create_index("ix_payment_attempts_provider_order_id", "payment_attempts", ["provider_order_id"], unique=True)


def downgrade():
    op.drop_index("ix_payment_attempts_provider_order_id", table_name="payment_attempts")
    op.drop_column("payment_attempts", "provider_order_id")
