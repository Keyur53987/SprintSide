"""Reviewed changes to published task commitments."""
from alembic import op
import sqlalchemy as sa

revision = '0007_changes'
down_revision = '0006_meet_controls'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'delivery_changes',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('project_id', sa.String(36), sa.ForeignKey('projects.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('plan_id', sa.String(36), sa.ForeignKey('delivery_plans.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('created_at', sa.Integer(), nullable=False),
        sa.Column('created_by', sa.String(36), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('data', sa.JSON(), nullable=False),
        sa.CheckConstraint("status IN ('Proposed','Scope accepted','Applied','Cancelled')", name='delivery_change_status'),
    )
    op.create_index('ix_delivery_changes_project', 'delivery_changes', ['project_id', 'created_at', 'id'])


def downgrade():
    op.drop_table('delivery_changes')
