from alembic import op
import sqlalchemy as sa

revision = '20261215_monthly'
down_revision = '20261214_checkout_url'
branch_labels = depends_on = None


def upgrade():
    op.create_table('evidence_purges',
        sa.Column('inspection_id', sa.String(36), primary_key=True),
        sa.Column('bucket', sa.String(255), nullable=False),
        sa.Column('queued_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('monthly_claims',
        sa.Column('identity', sa.String(64), primary_key=True),
        sa.Column('slot', sa.Integer(), primary_key=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False, index=True))


def downgrade():
    op.drop_table('evidence_purges')
    op.drop_table('monthly_claims')
