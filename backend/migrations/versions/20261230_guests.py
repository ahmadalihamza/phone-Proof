"""Scoped guest reservations. Existing shop sessions and usage remain unchanged."""
import sqlalchemy as sa
from alembic import op

revision = '20261230_guests'
down_revision = '20261229_creem_order'
branch_labels = depends_on = None


def upgrade():
    op.create_table('guest_holds',
        sa.Column('session_id',sa.String(36),sa.ForeignKey('shop_sessions.id'),primary_key=True),
        sa.Column('sponsor_id',sa.String(36),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('term_id',sa.String(36),sa.ForeignKey('subscriptions.id'),nullable=False),
        sa.Column('inspection_key',sa.String(36),unique=True,nullable=False),
        sa.Column('binding',sa.String(64),unique=True),
        sa.Column('consent_version',sa.String(20)),
        sa.Column('until',sa.DateTime(timezone=True),nullable=False),
        sa.Column('model',sa.String(100),nullable=False),
        sa.Column('progress',sa.Integer,nullable=False),
        sa.Column('total',sa.Integer,nullable=False),
        sa.Column('remaining',sa.Integer))
    op.create_index('ix_guest_holds_term_id','guest_holds',['term_id'])


def downgrade():
    if op.get_bind().scalar(sa.text('SELECT count(*) FROM guest_holds')):
        raise RuntimeError('Preserve the guest audit ledger. Roll back application code only.')
    op.drop_table('guest_holds')
