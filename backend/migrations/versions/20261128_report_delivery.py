"""Durable PDF generation results and append-only report supersession."""
from alembic import op
import sqlalchemy as sa

revision = '20261128_report_delivery'
down_revision = '20261128_shop_platform'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('report_pdf_delivery',
        sa.Column('report_id', sa.String(36), sa.ForeignKey('reports.id'), primary_key=True),
        sa.Column('cache_key', sa.String(64), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('content', sa.LargeBinary(), nullable=True),
        sa.Column('attempted_at', sa.DateTime(timezone=True), nullable=False))
    op.create_table('report_supersessions',
        sa.Column('report_id', sa.String(36), sa.ForeignKey('reports.id'), primary_key=True),
        sa.Column('replacement_id', sa.String(36), sa.ForeignKey('reports.id'), unique=True, nullable=False),
        sa.Column('reason', sa.String(300), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))
    if op.get_bind().dialect.name == 'sqlite':
        for action in ('UPDATE', 'DELETE'):
            op.execute(f"CREATE TRIGGER report_supersessions_{action.lower()} BEFORE {action} ON report_supersessions BEGIN SELECT RAISE(ABORT,'Immutable report supersession'); END")
    elif op.get_bind().dialect.name == 'postgresql':
        op.execute('CREATE TRIGGER report_supersessions_immutable BEFORE UPDATE OR DELETE ON report_supersessions FOR EACH ROW EXECUTE FUNCTION phoneproof_immutable()')


def downgrade():
    op.drop_table('report_supersessions')
    op.drop_table('report_pdf_delivery')
