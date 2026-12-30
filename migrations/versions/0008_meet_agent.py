"""Self-hosted meeting agent queue and worker availability."""
from alembic import op
import sqlalchemy as sa

revision = '0008_meet_agent'
down_revision = '0007_changes'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('meeting_agent_hosts',
        sa.Column('id', sa.String(64), primary_key=True),
        sa.Column('workspace_id', sa.String(36), sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False),
        sa.Column('last_seen', sa.Integer(), nullable=False),
        sa.Column('state', sa.String(16), nullable=False))
    op.create_index('ix_meeting_agent_hosts_workspace_id', 'meeting_agent_hosts', ['workspace_id'])
    op.create_table('meeting_agent_runs',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('project_id', sa.String(36), sa.ForeignKey('projects.id', ondelete='CASCADE'), nullable=False),
        sa.Column('requested_by', sa.String(36), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('host_id', sa.String(64), sa.ForeignKey('meeting_agent_hosts.id', ondelete='SET NULL')),
        sa.Column('request_hash', sa.String(64), nullable=False),
        sa.Column('meeting_code', sa.String(12), nullable=False),
        sa.Column('title', sa.String(160), nullable=False),
        sa.Column('scheduled_at', sa.Integer(), nullable=False),
        sa.Column('max_minutes', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(24), nullable=False),
        sa.Column('cancel_requested', sa.Integer(), nullable=False),
        sa.Column('lease_until', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.Integer(), nullable=False),
        sa.Column('updated_at', sa.Integer(), nullable=False),
        sa.Column('data', sa.JSON(), nullable=False),
        sa.CheckConstraint("status IN ('Scheduled','Joining','Waiting','Recording','Transcribing','Completed','Failed','Cancelled')", name='agent_run_status'),
        sa.CheckConstraint('max_minutes >= 1 AND max_minutes <= 120', name='agent_duration'))
    op.create_index('ix_meeting_agent_runs_project_id', 'meeting_agent_runs', ['project_id'])
    op.create_index('ix_agent_due', 'meeting_agent_runs', ['status', 'scheduled_at'])


def downgrade():
    op.drop_table('meeting_agent_runs')
    op.drop_table('meeting_agent_hosts')
