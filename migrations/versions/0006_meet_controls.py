"""Meet retry accounting and retained import deletion markers."""
from alembic import op
import sqlalchemy as sa

revision = '0006_meet_controls'
down_revision = '0005_allocation'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('meet_mappings') as batch:
        batch.add_column(sa.Column('failures', sa.Integer(), nullable=False, server_default='0'))
        batch.add_column(sa.Column('last_sync', sa.Integer(), nullable=False, server_default='0'))
    foreign_key = next(f for f in sa.inspect(op.get_bind()).get_foreign_keys('meet_imports') if f['constrained_columns'] == ['meeting_id'])
    with op.batch_alter_table('meet_imports', naming_convention={'fk': 'fk_%(table_name)s_%(column_0_name)s'}) as batch:
        batch.drop_constraint(foreign_key['name'] or 'fk_meet_imports_meeting_id', type_='foreignkey')
        batch.alter_column('meeting_id', existing_type=sa.String(36), nullable=True)
        batch.create_foreign_key('fk_meet_import_meeting', 'meetings', ['meeting_id'], ['id'], ondelete='SET NULL')


def downgrade():
    op.execute(sa.text('DELETE FROM meet_imports WHERE meeting_id IS NULL'))
    with op.batch_alter_table('meet_imports') as batch:
        batch.drop_constraint('fk_meet_import_meeting', type_='foreignkey')
        batch.alter_column('meeting_id', existing_type=sa.String(36), nullable=False)
        batch.create_foreign_key('fk_meet_import_meeting', 'meetings', ['meeting_id'], ['id'], ondelete='CASCADE')
    with op.batch_alter_table('meet_mappings') as batch:
        batch.drop_column('last_sync')
        batch.drop_column('failures')
