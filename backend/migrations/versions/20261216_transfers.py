from alembic import op
import sqlalchemy as sa

revision='20261216_transfers'
down_revision='20261215_monthly'
branch_labels=depends_on=None


def upgrade():
    op.create_table('manual_transfers',
        sa.Column('id',sa.String(36),primary_key=True),
        sa.Column('user_id',sa.String(36),sa.ForeignKey('users.id'),nullable=False),
        sa.Column('pending_owner',sa.String(36),unique=True),
        sa.Column('reference',sa.String(30),nullable=False),
        sa.Column('reserved',sa.String(30),unique=True),
        sa.Column('terms',sa.JSON(),nullable=False),
        sa.Column('proof',sa.LargeBinary()),
        sa.Column('status',sa.String(16),nullable=False),
        sa.Column('reason',sa.String(300),nullable=False),
        sa.Column('reviewer',sa.String(36),sa.ForeignKey('users.id')),
        sa.Column('transaction_id',sa.String(36),sa.ForeignKey('transactions.id'),unique=True),
        sa.Column('created_at',sa.DateTime(timezone=True),nullable=False),
        sa.Column('reviewed_at',sa.DateTime(timezone=True)))


def downgrade():
    if op.get_bind().scalar(sa.text('SELECT count(*) FROM manual_transfers')):
        raise RuntimeError('Preserve payment records before rollback')
    op.drop_table('manual_transfers')
