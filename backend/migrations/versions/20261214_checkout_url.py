"""Retain the provider checkout URL for resumable payment attempts."""
from alembic import op
import sqlalchemy as sa

revision = '20261214_checkout_url'
down_revision = '20261128_report_delivery'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('payment_attempts', sa.Column('checkout_url', sa.String(2048), nullable=True))


def downgrade():
    op.drop_column('payment_attempts', 'checkout_url')
