"""Bind Google identities to existing PhoneProof users and store one-time challenges."""
from alembic import op
import sqlalchemy as sa

revision = '20261119_google_signin'
down_revision = '20261018_payment_records'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('google_subject', sa.String(255), nullable=True))
    op.create_index('ix_users_google_subject', 'users', ['google_subject'], unique=True)
    op.create_table('google_challenges',
                    sa.Column('nonce_hash', sa.String(64), primary_key=True),
                    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_google_challenges_expires_at', 'google_challenges', ['expires_at'])


def downgrade():
    op.drop_table('google_challenges')
    op.drop_index('ix_users_google_subject', table_name='users')
    op.drop_column('users', 'google_subject')
