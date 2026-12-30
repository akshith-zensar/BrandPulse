"""Request schemas."""
from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class StartRequest(BaseModel):
    message: str = Field(default="", description="Opening user message")
    context: dict[str, Any] | None = Field(default=None, description="Seed data for the session")


class ResumeRequest(BaseModel):
    session_id: str
    message: str


class BrandPulseStoryRequest(BaseModel):
    title: str | None = Field(default=None, max_length=500)
    source_url: HttpUrl | None = None
    content: str = Field(min_length=40, max_length=50_000)


class BrandPulseNewsDraftRequest(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    source_url: HttpUrl


class PosterRequest(BaseModel):
    headline: str = Field(min_length=1, max_length=90, pattern=r"\S")
    background: Literal["sdxl", "template"]
    job_id: UUID | None = None


class BrandPulseReviewRequest(BaseModel):
    action: Literal["edit", "approve", "request_changes", "reject"]
    draft_text: str | None = Field(default=None, max_length=10_000)
    note: str | None = Field(default=None, max_length=2_000)
    reviewer: str = Field(default="Pilot reviewer", min_length=1, max_length=120)
