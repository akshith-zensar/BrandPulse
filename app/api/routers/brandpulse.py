"""BrandPulse pilot API: story intake, review queue, and human decisions."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from api.schemas.input import (
    BrandPulseNewsDraftRequest,
    BrandPulseReviewRequest,
    BrandPulseStoryRequest,
)
from db.base import AsyncSessionLocal
from db.models import BusinessUnit
from ingestion.connectors.article_reader import ArticleTextError
from ingestion.connectors.tavily_news import (
    NewsSearchError,
    NewsSearchRateLimitError,
    search_latest_news,
)
from services.brandpulse import (
    create_story,
    generate_story_from_news_link,
    get_overview,
    record_review,
    score_news_articles,
)
from services.brandpulse_ai import AIDraftError, AIConfigurationError
from services.brandpulse_vectors import ChromaStoreError

router = APIRouter()


@router.get("/overview")
async def overview() -> dict:
    async with AsyncSessionLocal() as session:
        return await get_overview(session)


@router.get("/news/search")
async def search_news() -> dict:
    try:
        articles = await search_latest_news()
    except NewsSearchRateLimitError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except NewsSearchError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    async with AsyncSessionLocal() as session:
        businesses = list(
            (await session.scalars(
                select(BusinessUnit)
                .where(BusinessUnit.enabled.is_(True))
                .order_by(BusinessUnit.name)
            )).all()
        )
    return {"source": "Tavily", "articles": score_news_articles(articles, businesses)}


@router.post("/news/generate")
async def generate_news_drafts(request: BrandPulseNewsDraftRequest) -> dict:
    async with AsyncSessionLocal() as session:
        try:
            return await generate_story_from_news_link(
                session,
                title=request.title,
                source_url=str(request.source_url),
            )
        except ArticleTextError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except AIConfigurationError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AIDraftError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except ChromaStoreError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/stories")
async def add_story(request: BrandPulseStoryRequest) -> dict:
    async with AsyncSessionLocal() as session:
        try:
            return await create_story(
                session,
                title=request.title,
                source_url=str(request.source_url) if request.source_url else None,
                content=request.content,
                ai_drafts=True,
            )
        except AIConfigurationError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except AIDraftError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except ChromaStoreError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.patch("/drafts/{draft_id}/review")
async def review_draft(draft_id: str, request: BrandPulseReviewRequest) -> dict:
    async with AsyncSessionLocal() as session:
        try:
            return await record_review(
                session,
                draft_id,
                action=request.action,
                draft_text=request.draft_text,
                note=request.note,
                reviewer=request.reviewer,
            )
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ChromaStoreError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
