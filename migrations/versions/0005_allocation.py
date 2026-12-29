"""Project decisions and approved daily task reservations."""
from alembic import op
import sqlalchemy as sa

revision = '0005_allocation'
down_revision = '0004_delivery'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'project_decisions',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('project_id', sa.String(36), sa.ForeignKey('projects.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('plan_id', sa.String(36), sa.ForeignKey('delivery_plans.id', ondelete='SET NULL')),
        sa.Column('actor_name', sa.String(120), nullable=False),
        sa.Column('actor_id', sa.String(36), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('kind', sa.String(16), nullable=False),
        sa.Column('title', sa.String(160), nullable=False),
        sa.Column('rationale', sa.Text(), nullable=False),
        sa.Column('created_at', sa.Integer(), nullable=False),
        sa.Column('details', sa.JSON(), nullable=False),
    )
    op.create_index('ix_decisions_project_history', 'project_decisions', ['project_id', 'created_at', 'id'])
    op.create_table(
        'task_reservations',
        sa.Column('task_id', sa.Integer(), sa.ForeignKey('project_tasks.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('day', sa.Date(), primary_key=True),
        sa.Column('workspace_id', sa.String(36), nullable=False),
        sa.Column('user_id', sa.String(36), nullable=False),
        sa.Column('minutes', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['workspace_id', 'user_id'], ['memberships.workspace_id', 'memberships.user_id'], ondelete='CASCADE'),
        sa.CheckConstraint('minutes > 0 AND minutes <= 1440', name='task_reservation_minutes'),
    )
    op.create_index('ix_task_reservations_window', 'task_reservations', ['workspace_id', 'day'])


def downgrade():
    op.drop_table('task_reservations')
    op.drop_table('project_decisions')
