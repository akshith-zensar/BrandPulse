"""Add BrandPulse pilot tables.

Revision ID: 0002_brandpulse
Revises: 0001_initial
"""
from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "0002_brandpulse"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "business_units",
        sa.Column("business_id", sa.String(length=32), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("tone_guidance", sa.Text(), nullable=False),
        sa.Column("topics", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "stories",
        sa.Column("story_id", sa.String(length=36), primary_key=True),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("source_url", sa.String(length=2000)),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("stop_reason", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_stories_status", "stories", ["status"])
    op.create_table(
        "drafts",
        sa.Column("draft_id", sa.String(length=36), primary_key=True),
        sa.Column("story_id", sa.String(length=36), sa.ForeignKey("stories.story_id"), nullable=False),
        sa.Column("business_id", sa.String(length=32), sa.ForeignKey("business_units.business_id"), nullable=False),
        sa.Column("relevance_reason", sa.Text(), nullable=False),
        sa.Column("initial_text", sa.Text(), nullable=False),
        sa.Column("edited_text", sa.Text()),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("use_by", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewer_note", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_drafts_story_id", "drafts", ["story_id"])
    op.create_index("ix_drafts_business_id", "drafts", ["business_id"])
    op.create_index("ix_drafts_status", "drafts", ["status"])
    op.create_table(
        "review_decisions",
        sa.Column("review_id", sa.String(length=36), primary_key=True),
        sa.Column("draft_id", sa.String(length=36), sa.ForeignKey("drafts.draft_id"), nullable=False),
        sa.Column("reviewer", sa.String(length=120), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("final_text", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_review_decisions_draft_id", "review_decisions", ["draft_id"])


def downgrade() -> None:
    op.drop_index("ix_review_decisions_draft_id", table_name="review_decisions")
    op.drop_table("review_decisions")
    op.drop_index("ix_drafts_status", table_name="drafts")
    op.drop_index("ix_drafts_business_id", table_name="drafts")
    op.drop_index("ix_drafts_story_id", table_name="drafts")
    op.drop_table("drafts")
    op.drop_index("ix_stories_status", table_name="stories")
    op.drop_table("stories")
    op.drop_table("business_units")
