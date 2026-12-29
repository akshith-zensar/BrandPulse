"""Local Chroma storage for approved drafts and similar-draft lookup."""
from __future__ import annotations

import asyncio
from functools import lru_cache
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Draft, Story
from shared.config import get_settings

COLLECTION_NAME = "approved_brandpulse_drafts"
MAX_REFERENCES = 3
MAX_COSINE_DISTANCE = 0.4


class ChromaStoreError(RuntimeError):
    """Raised when an approved-draft Chroma operation fails."""


def _configured_path() -> str:
    path = Path(get_settings().chroma_path).expanduser()
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[1] / path
    return str(path.resolve())


@lru_cache(maxsize=4)
def _get_collection(path: str) -> Any:
    client = chromadb.PersistentClient(
        path=path,
        settings=ChromaSettings(anonymized_telemetry=False),
    )
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def _draft_document(story: Story, final_text: str) -> str:
    return (
        f"Story headline: {story.title}\n"
        f"Approved LinkedIn post:\n{final_text}"
    )


def _upsert_approved_draft(
    *,
    path: str,
    draft_id: str,
    business_id: str,
    story: Story,
    final_text: str,
    approved_at: str,
) -> None:
    collection = _get_collection(path)
    collection.upsert(
        ids=[draft_id],
        documents=[_draft_document(story, final_text)],
        metadatas=[
            {
                "business_id": business_id,
                "story_title": story.title,
                "draft_text": final_text,
                "source_url": story.source_url or "",
                "approved_at": approved_at,
            }
        ],
    )


async def sync_approved_drafts(session: AsyncSession) -> None:
    """Add any SQLite-approved drafts missing from Chroma, safely retrying failures."""
    rows = (
        await session.execute(
            select(Draft, Story)
            .join(Story, Story.story_id == Draft.story_id)
            .where(Draft.status == "approved")
            .order_by(Draft.updated_at)
        )
    ).all()
    if not rows:
        return

    path = _configured_path()
    try:
        collection = await asyncio.to_thread(_get_collection, path)
        stored_ids = await asyncio.to_thread(
            lambda: set(collection.get(include=["metadatas"])["ids"])
        )
        for draft, story in rows:
            if draft.draft_id in stored_ids:
                continue
            await asyncio.to_thread(
                _upsert_approved_draft,
                path=path,
                draft_id=draft.draft_id,
                business_id=draft.business_id,
                story=story,
                final_text=draft.edited_text or draft.initial_text,
                approved_at=draft.updated_at.isoformat(),
            )
    except Exception as exc:
        raise ChromaStoreError(
            "Chroma could not save approved drafts. Check CHROMA_PATH and retry."
        ) from exc


def _find_similar(
    *,
    path: str,
    business_id: str,
    story_title: str,
    article_text: str,
) -> list[dict[str, Any]]:
    collection = _get_collection(path)
    count = collection.count()
    if count == 0:
        return []

    result = collection.query(
        query_texts=[f"{story_title}\n{article_text[:4000]}"],
        n_results=min(MAX_REFERENCES, count),
        where={"business_id": business_id},
        include=["metadatas", "distances"],
    )
    documents: list[dict[str, Any]] = []
    metadatas = result.get("metadatas") or [[]]
    distances = result.get("distances") or [[]]
    for metadata, distance in zip(metadatas[0], distances[0]):
        if metadata is None or distance is None or distance > MAX_COSINE_DISTANCE:
            continue
        documents.append(
            {
                "story_title": metadata.get("story_title", ""),
                "draft_text": metadata.get("draft_text", ""),
                "source_url": metadata.get("source_url", ""),
                "similarity_score": round(max(0.0, 1.0 - distance), 3),
            }
        )
    return documents


async def find_similar_approved_drafts(
    *,
    business_id: str,
    story_title: str,
    article_text: str,
) -> list[dict[str, Any]]:
    try:
        return await asyncio.to_thread(
            _find_similar,
            path=_configured_path(),
            business_id=business_id,
            story_title=story_title,
            article_text=article_text,
        )
    except Exception as exc:
        raise ChromaStoreError(
            "Chroma could not search approved drafts. Check CHROMA_PATH and retry."
        ) from exc
