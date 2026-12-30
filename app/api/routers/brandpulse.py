"""BrandPulse pilot API: story intake, review queue, and human decisions."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import JSONResponse
from sqlalchemy import select

from api.schemas.input import (
    BrandPulseNewsDraftRequest,
    BrandPulseReviewRequest,
    BrandPulseStoryRequest,
    PosterRequest,
)
from db.base import AsyncSessionLocal
from db.models import BusinessUnit, Draft
from services.posters import PosterError, create_poster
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


@router.post("/drafts/{draft_id}/poster", response_class=Response)
async def poster(draft_id: str, request: PosterRequest) -> Response:
    async with AsyncSessionLocal() as session:
        draft = await session.get(Draft, draft_id)
        if draft is None:
            raise HTTPException(404, "Draft not found.")
        if draft.status != "approved":
            raise HTTPException(409, "Approve this draft before creating a poster.")
        business, text = draft.business_id, draft.edited_text or draft.initial_text
    try:
        png = await create_poster(
            business, text, request.headline, request.background == "sdxl", request.job_id
        )
        if isinstance(png, dict):
            return JSONResponse(png, status_code=202, headers={"Cache-Control": "no-store"})
    except PosterError as exc:
        raise HTTPException(502, str(exc)) from exc
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})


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
