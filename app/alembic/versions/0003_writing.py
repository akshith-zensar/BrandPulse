"""Versioned writing resources, isolated trials and draft provenance."""
from alembic import op
import sqlalchemy as sa

revision = "0003_writing"
down_revision = "0002_brandpulse"
branch_labels = depends_on = None


def business(primary=False):
    return sa.Column("business_id", sa.String(32), sa.ForeignKey("business_units.business_id"),
                     primary_key=primary, nullable=False)


def created():
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade():
    op.create_table("writing_library",
        sa.Column("entry_id", sa.String(36), primary_key=True),
        sa.Column("version", sa.Integer, primary_key=True), business(),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("source", sa.Text, nullable=False),
        sa.Column("reviewer", sa.String(120), nullable=False),
        sa.Column("expires", sa.String(10)),
        sa.Column("note", sa.Text, nullable=False), created())
    op.create_index("ix_writing_library_business_id", "writing_library", ["business_id"])
    op.create_table("writing_cases", business(True),
        sa.Column("slot", sa.Integer, primary_key=True),
        sa.Column("original", sa.JSON, nullable=False),
        sa.Column("assessment", sa.JSON), sa.Column("comparison", sa.JSON), created())
    op.create_table("draft_contexts",
        sa.Column("draft_id", sa.String(36), sa.ForeignKey("drafts.draft_id"), primary_key=True),
        sa.Column("details", sa.JSON, nullable=False))
    op.create_table("match_feedback",
        sa.Column("story_id", sa.String(36), sa.ForeignKey("stories.story_id"), primary_key=True),
        business(True), sa.Column("issue", sa.String(24), nullable=False),
        sa.Column("note", sa.Text, nullable=False))


def downgrade():
    for name in ("match_feedback", "draft_contexts", "writing_cases", "writing_library"):
        op.drop_table(name)
