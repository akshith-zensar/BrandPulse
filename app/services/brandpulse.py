"""SQLite-backed pilot workflow for story intake, draft creation, and review."""
from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ingestion.connectors.article_reader import fetch_article_text
from db.base import AsyncSessionLocal
from db.models import BusinessUnit, Draft, ReviewDecision, Story
from shared.config import get_settings
from services.brandpulse_ai import generate_linkedin_post
from services.brandpulse_vectors import (
    find_similar_approved_drafts,
    sync_approved_drafts,
)

SENSITIVE_TERMS = re.compile(
    r"\b(death|deaths|dead|died|killed|killings|fatal|fatalities|"
    r"casualty|casualties|injury|injuries|injured|disaster|flood|floods|flooding|"
    r"cyclone|earthquake|landslide|wildfire|violence|riot|communal|religious|"
    r"religion|election|political party)\b",
    re.IGNORECASE,
)

PILOT_BUSINESSES = (
    {
        "business_id": "ceat",
        "name": "CEAT",
        "tone_guidance": "Consumer-friendly, energetic, and focused on road safety.",
        "topics": ["monsoon", "rain", "tyre", "tire", "road", "vehicle", "driving"],
    },
    {
        "business_id": "kec",
        "name": "KEC International",
        "tone_guidance": "Business-focused, credible, and focused on infrastructure resilience.",
        "topics": ["monsoon", "rain", "infrastructure", "transmission", "power", "energy", "construction"],
    },
    {
        "business_id": "zensar",
        "name": "Zensar",
        "tone_guidance": (
            "Technical thought leadership focused on AI, digital transformation, "
            "and enterprise technology."
        ),
        "topics": [
            "AI",
            "artificial intelligence",
            "digital transformation",
            "technology",
            "software",
            "cloud",
            "cybersecurity",
            "data analytics",
            "automation",
            "IT services",
        ],
    },
    {
        "business_id": "raychem",
        "name": "Raychem RPG",
        "tone_guidance": (
            "Engineering-led and technically credible, focused on electrical "
            "products, energy infrastructure, and reliability."
        ),
        "topics": [
            "electrical",
            "cable",
            "cables",
            "power",
            "energy",
            "transmission",
            "distribution",
            "grid",
            "substation",
            "railway",
            "industrial heating",
        ],
    },
)

MATCH_THRESHOLD = 30
SHARED_TOPICS = {"monsoon", "rain"}


async def seed_pilot_businesses() -> None:
    async with AsyncSessionLocal() as session:
        for business_data in PILOT_BUSINESSES:
            business = await session.get(BusinessUnit, business_data["business_id"])
            if business is None:
                session.add(BusinessUnit(**business_data, enabled=True))
        await session.commit()


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    return _as_utc(value).isoformat() if value else None


def _normalize_content(content: str) -> str:
    return " ".join(content.split())


def _content_hash(content: str) -> str:
    return hashlib.sha256(_normalize_content(content).casefold().encode("utf-8")).hexdigest()


def _story_title(title: str | None, content: str) -> str:
    if title and title.strip():
        return title.strip()
    first_sentence = re.split(r"(?<=[.!?])\s+", _normalize_content(content), maxsplit=1)[0]
    return first_sentence[:497] + ("..." if len(first_sentence) > 500 else "")


def _sensitive_reason(content: str) -> str | None:
    match = SENSITIVE_TERMS.search(content)
    if match:
        return f"Sensitive story stopped: the text mentions “{match.group(0)}”."
    return None


def _topic_fit(business: BusinessUnit, title: str, text: str) -> tuple[int, list[str]]:
    normalized_title = title.casefold()
    normalized_text = text.casefold()
    matched: list[str] = []
    score = 0
    for topic in business.topics or []:
        normalized_topic = topic.casefold()
        pattern = rf"(?<!\w){re.escape(normalized_topic)}(?!\w)"
        if re.search(pattern, normalized_title):
            matched.append(topic)
            score += 20 if normalized_topic in SHARED_TOPICS else 35
        elif re.search(pattern, normalized_text):
            matched.append(topic)
            score += 10 if normalized_topic in SHARED_TOPICS else 22
    return min(score, 100), matched


def _relevance_reason(business: BusinessUnit, title: str, text: str) -> str | None:
    score, matched = _topic_fit(business, title, text)
    if score < MATCH_THRESHOLD:
        return None
    if not matched:
        return None
    labels = ", ".join(matched[:3])
    return f"Topic fit {score}/100: related to {business.name}'s focus on {labels}."


def score_news_articles(
    articles: list[dict[str, str]], businesses: list[BusinessUnit]
) -> list[dict[str, Any]]:
    scored_articles: list[dict[str, Any]] = []
    for article in articles:
        title = article.get("title", "")
        summary = article.get("summary", "")
        business_matches = []
        for business in businesses:
            score, matched_topics = _topic_fit(business, title, summary)
            is_match = score >= MATCH_THRESHOLD
            business_matches.append(
                {
                    "business_id": business.business_id,
                    "business_name": business.name,
                    "score": score,
                    "matched": is_match,
                    "reason": (
                        f"Related to {', '.join(matched_topics[:3])}."
                        if is_match
                        else "No strong topic match."
                    ),
                }
            )
        best_score = max((match["score"] for match in business_matches), default=0)
        scored_articles.append(
            {
                **article,
                "summary": summary,
                "business_matches": business_matches,
                "best_match_score": best_score,
            }
        )
    return sorted(
        scored_articles,
        key=lambda article: (article["best_match_score"], article.get("published_at", "")),
        reverse=True,
    )


async def _serialize_draft(session: AsyncSession, draft: Draft) -> dict[str, Any]:
    business = await session.get(BusinessUnit, draft.business_id)
    story = await session.get(Story, draft.story_id)
    return {
        "draft_id": draft.draft_id,
        "story_id": draft.story_id,
        "story_title": story.title if story else "",
        "story_content": story.content if story else "",
        "source_url": story.source_url if story else None,
        "business_id": draft.business_id,
        "business_name": business.name if business else draft.business_id,
        "relevance_reason": draft.relevance_reason,
        "initial_text": draft.initial_text,
        "draft_text": draft.edited_text or draft.initial_text,
        "status": draft.status,
        "use_by": _iso(draft.use_by),
        "reviewer_note": draft.reviewer_note,
        "created_at": _iso(draft.created_at),
    }


async def create_story(
    session: AsyncSession,
    *,
    title: str | None,
    source_url: str | None,
    content: str,
    ai_drafts: bool = False,
) -> dict[str, Any]:
    cleaned_content = _normalize_content(content)
    digest = _content_hash(cleaned_content)
    conditions = [Story.content_hash == digest]
    if source_url:
        conditions.append(Story.source_url == source_url)

    existing = await session.scalar(select(Story).where(or_(*conditions)))
    if existing is not None:
        return await serialize_story(session, existing, duplicate=True)

    now = _utcnow()
    actual_title = _story_title(title, cleaned_content)
    stop_reason = _sensitive_reason(f"{actual_title}\n{cleaned_content}")
    businesses: list[BusinessUnit] = []
    matched_businesses: list[tuple[BusinessUnit, str]] = []
    generated_drafts: dict[str, str] = {}
    if not stop_reason:
        businesses = list(
            (await session.scalars(
                select(BusinessUnit).where(BusinessUnit.enabled.is_(True)).order_by(BusinessUnit.name)
            )).all()
        )
        matched_businesses = [
            (business, reason)
            for business in businesses
            if (reason := _relevance_reason(business, actual_title, cleaned_content))
        ]
        if ai_drafts:
            if matched_businesses:
                await sync_approved_drafts(session)
            for business, _ in matched_businesses:
                references = await find_similar_approved_drafts(
                    business_id=business.business_id,
                    story_title=actual_title,
                    article_text=cleaned_content,
                )
                generated_drafts[business.business_id] = await generate_linkedin_post(
                    business,
                    story_title=actual_title,
                    story_url=source_url,
                    article_text=cleaned_content,
                    similar_references=references,
                )

    story = Story(
        story_id=str(uuid.uuid4()),
        title=actual_title,
        source_url=source_url,
        content=cleaned_content,
        content_hash=digest,
        status="stopped" if stop_reason else "processing",
        stop_reason=stop_reason,
        created_at=now,
    )
    session.add(story)
    await session.flush()

    if not stop_reason:
        for business, reason in matched_businesses:
            session.add(
                Draft(
                    draft_id=str(uuid.uuid4()),
                    story_id=story.story_id,
                    business_id=business.business_id,
                    relevance_reason=reason,
                    initial_text=generated_drafts[business.business_id] if ai_drafts else "",
                    edited_text=None,
                    status="pending_review",
                    use_by=now + timedelta(hours=48),
                    reviewer_note=None,
                    created_at=now,
                    updated_at=now,
                )
            )
        story.status = "processed" if matched_businesses else "no_match"

    await session.commit()
    await session.refresh(story)
    return await serialize_story(session, story)


async def serialize_story(
    session: AsyncSession, story: Story, *, duplicate: bool = False
) -> dict[str, Any]:
    drafts = list(
        (await session.scalars(
            select(Draft).where(Draft.story_id == story.story_id).order_by(Draft.created_at)
        )).all()
    )
    return {
        "story_id": story.story_id,
        "title": story.title,
        "source_url": story.source_url,
        "status": story.status,
        "stop_reason": story.stop_reason,
        "created_at": _iso(story.created_at),
        "duplicate": duplicate,
        "drafts": [await _serialize_draft(session, draft) for draft in drafts],
    }


async def get_overview(session: AsyncSession) -> dict[str, Any]:
    drafts = list((await session.scalars(select(Draft).order_by(Draft.created_at.desc()))).all())
    now = _utcnow()
    changed = False
    for draft in drafts:
        if draft.status in {"pending_review", "changes_requested"} and _as_utc(draft.use_by) <= now:
            draft.status = "expired"
            draft.updated_at = now
            changed = True
    if changed:
        await session.commit()

    stories = list(
        (await session.scalars(select(Story).order_by(Story.created_at.desc()).limit(100))).all()
    )
    businesses = list(
        (await session.scalars(
            select(BusinessUnit).where(BusinessUnit.enabled.is_(True)).order_by(BusinessUnit.name)
        )).all()
    )
    stories_by_id = {story.story_id: story for story in stories}
    visible_drafts = [draft for draft in drafts if draft.story_id in stories_by_id]
    serialized_drafts = [await _serialize_draft(session, draft) for draft in visible_drafts]
    settings = get_settings()
    return {
        "ai_configured": bool(settings.groq_api_key),
        "news_search_configured": bool(settings.tavily_api_key),
        "businesses": [
            {
                "business_id": business.business_id,
                "name": business.name,
                "tone_guidance": business.tone_guidance,
                "topics": business.topics,
            }
            for business in businesses
        ],
        "stats": {
            "stories": len(stories),
            "pending_review": sum(draft.status == "pending_review" for draft in visible_drafts),
            "approved": sum(draft.status == "approved" for draft in visible_drafts),
            "stopped": sum(story.status == "stopped" for story in stories),
            "expired": sum(draft.status == "expired" for draft in visible_drafts),
        },
        "drafts": serialized_drafts,
        "stories": [
            {
                "story_id": story.story_id,
                "title": story.title,
                "source_url": story.source_url,
                "status": story.status,
                "stop_reason": story.stop_reason,
                "created_at": _iso(story.created_at),
                "draft_count": sum(draft.story_id == story.story_id for draft in visible_drafts),
            }
            for story in stories
        ],
    }


async def record_review(
    session: AsyncSession,
    draft_id: str,
    *,
    action: str,
    draft_text: str | None,
    note: str | None,
    reviewer: str,
) -> dict[str, Any]:
    draft = await session.get(Draft, draft_id)
    if draft is None:
        raise LookupError("Draft not found.")

    now = _utcnow()
    if draft.status in {"pending_review", "changes_requested"} and _as_utc(draft.use_by) <= now:
        draft.status = "expired"
        draft.updated_at = now
        await session.commit()
        raise ValueError("This draft has expired and can no longer be reviewed.")
    if draft.status in {"approved", "rejected", "expired"}:
        raise ValueError(f"This draft is already {draft.status.replace('_', ' ')}.")

    if action == "edit":
        if not draft_text or not draft_text.strip():
            raise ValueError("Draft text cannot be empty.")
        draft.edited_text = draft_text.strip()
    else:
        if draft_text is not None:
            if not draft_text.strip():
                raise ValueError("Draft text cannot be empty.")
            draft.edited_text = draft_text.strip()
        draft.status = {
            "approve": "approved",
            "request_changes": "changes_requested",
            "reject": "rejected",
        }[action]
        draft.reviewer_note = note.strip() if note and note.strip() else None

    draft.updated_at = now
    session.add(
        ReviewDecision(
            review_id=str(uuid.uuid4()),
            draft_id=draft.draft_id,
            reviewer=reviewer.strip(),
            decision=action,
            note=note.strip() if note and note.strip() else None,
            final_text=(draft.edited_text or draft.initial_text) if action == "approve" else None,
            created_at=now,
        )
    )
    await session.commit()
    await session.refresh(draft)
    if action == "approve":
        await sync_approved_drafts(session)
    return await _serialize_draft(session, draft)


async def generate_story_from_news_link(
    session: AsyncSession,
    *,
    title: str,
    source_url: str,
) -> dict[str, Any]:
    content = await fetch_article_text(source_url)
    return await create_story(
        session,
        title=title,
        source_url=source_url,
        content=content,
        ai_drafts=True,
    )
