from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import api.routers.brandpulse as brandpulse_router
import db.base as db_base
from ingestion.connectors.tavily_news import NewsSearchRateLimitError
import services.brandpulse as brandpulse_service
import services.brandpulse_vectors as brandpulse_vectors
from api.main import app
from db.models import Draft


@pytest.fixture
def brandpulse_client(tmp_path, monkeypatch):
    test_engine = create_async_engine(
        f"sqlite+aiosqlite:///{tmp_path / 'brandpulse-test.db'}",
        poolclass=NullPool,
    )
    test_session_factory = async_sessionmaker(test_engine, expire_on_commit=False)
    monkeypatch.setattr(db_base, "engine", test_engine)
    monkeypatch.setattr(db_base, "AsyncSessionLocal", test_session_factory)
    monkeypatch.setattr(brandpulse_service, "AsyncSessionLocal", test_session_factory)
    monkeypatch.setattr(brandpulse_router, "AsyncSessionLocal", test_session_factory)

    async def fake_generate_linkedin_post(business, **_kwargs):
        return f"A LinkedIn draft for {business.name} about the story. #BrandPulse"

    async def fake_find_similar_approved_drafts(**_kwargs):
        return []

    async def fake_sync_approved_drafts(_session):
        return None

    monkeypatch.setattr(brandpulse_service, "generate_linkedin_post", fake_generate_linkedin_post)
    monkeypatch.setattr(
        brandpulse_service, "find_similar_approved_drafts", fake_find_similar_approved_drafts
    )
    monkeypatch.setattr(brandpulse_service, "sync_approved_drafts", fake_sync_approved_drafts)

    with TestClient(app) as test_client:
        yield test_client

    asyncio.run(test_engine.dispose())


def test_story_creates_separate_reviewable_business_drafts(brandpulse_client):
    response = brandpulse_client.post(
        "/api/v1/brandpulse/stories",
        json={
            "title": "Monsoon expected to reach Kerala early",
            "content": (
                "The monsoon is expected to reach Kerala early this year. "
                "The forecast gives communities and infrastructure teams time "
                "to prepare for seasonal rain."
            ),
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "processed"
    assert {draft["business_id"] for draft in result["drafts"]} == {"ceat", "kec"}
    assert len({draft["draft_text"] for draft in result["drafts"]}) == 2
    assert all(draft["status"] == "pending_review" for draft in result["drafts"])

    approved = brandpulse_client.patch(
        f"/api/v1/brandpulse/drafts/{result['drafts'][0]['draft_id']}/review",
        json={"action": "approve", "reviewer": "Pilot reviewer"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"


def test_new_businesses_are_seeded_and_match_their_topics(brandpulse_client):
    overview = brandpulse_client.get("/api/v1/brandpulse/overview")

    assert overview.status_code == 200
    assert {business["business_id"] for business in overview.json()["businesses"]} == {
        "ceat",
        "kec",
        "zensar",
        "raychem",
    }

    zensar_story = brandpulse_client.post(
        "/api/v1/brandpulse/stories",
        json={
            "title": "Artificial intelligence advances enterprise software",
            "content": (
                "Artificial intelligence is changing how enterprise software "
                "teams design and deliver digital services."
            ),
        },
    )
    raychem_story = brandpulse_client.post(
        "/api/v1/brandpulse/stories",
        json={
            "title": "New electrical cable system supports industrial heating",
            "content": (
                "The electrical cable system is designed for industrial heating "
                "applications and reliable operation."
            ),
        },
    )

    assert zensar_story.status_code == 200
    assert {draft["business_id"] for draft in zensar_story.json()["drafts"]} == {"zensar"}
    assert raychem_story.status_code == 200
    assert {draft["business_id"] for draft in raychem_story.json()["drafts"]} == {"raychem"}


def test_sensitive_story_is_stopped_without_drafts(brandpulse_client):
    response = brandpulse_client.post(
        "/api/v1/brandpulse/stories",
        json={
            "title": "Floods kill residents after heavy rain",
            "content": (
                "Floods kill residents after heavy rain. The article reports "
                "fatalities and describes the impact on the local community."
            ),
        },
    )

    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "stopped"
    assert "Sensitive story stopped" in result["stop_reason"]
    assert result["drafts"] == []


def test_duplicate_story_is_not_processed_twice(brandpulse_client):
    payload = {
        "title": "Power transmission project and seasonal rain",
        "content": (
            "The power transmission project is preparing for seasonal rain. "
            "Teams are reviewing infrastructure readiness ahead of the monsoon."
        ),
    }

    first = brandpulse_client.post("/api/v1/brandpulse/stories", json=payload)
    second = brandpulse_client.post("/api/v1/brandpulse/stories", json=payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["story_id"] == second.json()["story_id"]
    assert second.json()["duplicate"] is True


def test_draft_can_be_rejected_without_a_note(brandpulse_client):
    created = brandpulse_client.post(
        "/api/v1/brandpulse/stories",
        json={
            "title": "Monsoon rain and road safety",
            "content": (
                "Seasonal monsoon rain has renewed discussion about road safety "
                "and vehicle readiness across the region this week."
            ),
        },
    )
    assert created.status_code == 200
    draft_id = created.json()["drafts"][0]["draft_id"]

    rejected = brandpulse_client.patch(
        f"/api/v1/brandpulse/drafts/{draft_id}/review",
        json={"action": "reject"},
    )

    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["reviewer_note"] is None


def test_latest_news_search_returns_articles(brandpulse_client, monkeypatch):
    async def fake_search():
        return [{
            "title": "Monsoon rain update",
            "source_url": "https://news.example/monsoon",
            "publisher": "News Example",
            "published_at": "2025-01-02T03:04:05Z",
            "summary": "Rain and monsoon conditions are changing.",
        }]

    monkeypatch.setattr(brandpulse_router, "search_latest_news", fake_search)

    response = brandpulse_client.get("/api/v1/brandpulse/news/search")

    assert response.status_code == 200
    assert response.json()["articles"][0]["title"] == "Monsoon rain update"
    assert response.json()["articles"][0]["business_matches"]


def test_news_results_are_ranked_by_fit_and_show_no_match(brandpulse_client, monkeypatch):
    async def fake_search():
        return [
            {
                "title": "A company reports quarterly results",
                "source_url": "https://news.example/technology",
                "publisher": "News Example",
                "published_at": "2025-01-04T00:00:00Z",
                "summary": "The company reported its latest results.",
            },
            {
                "title": "Road safety report",
                "source_url": "https://news.example/roads",
                "publisher": "News Example",
                "published_at": "2025-01-02T00:00:00Z",
                "summary": "The report discusses road conditions.",
            },
            {
                "title": "Monsoon rain and transmission readiness",
                "source_url": "https://news.example/monsoon",
                "publisher": "News Example",
                "published_at": "2025-01-01T00:00:00Z",
                "summary": "Road teams and power infrastructure are preparing.",
            },
        ]

    monkeypatch.setattr(brandpulse_router, "search_latest_news", fake_search)

    response = brandpulse_client.get("/api/v1/brandpulse/news/search")

    assert response.status_code == 200
    articles = response.json()["articles"]
    assert [article["source_url"] for article in articles] == [
        "https://news.example/monsoon",
        "https://news.example/roads",
        "https://news.example/technology",
    ]
    assert {match["business_id"] for match in articles[0]["business_matches"] if match["matched"]} == {
        "ceat",
        "kec",
        "raychem",
    }
    assert articles[-1]["best_match_score"] == 0
    assert not any(match["matched"] for match in articles[-1]["business_matches"])


def test_latest_news_search_explains_upstream_rate_limit(brandpulse_client, monkeypatch):
    async def rate_limited_search():
        raise NewsSearchRateLimitError(
            "Tavily is rate-limiting news searches. Wait a few minutes and "
            "try again, or paste the article text below in the meantime."
        )

    monkeypatch.setattr(brandpulse_router, "search_latest_news", rate_limited_search)

    response = brandpulse_client.get("/api/v1/brandpulse/news/search")

    assert response.status_code == 503
    assert "rate-limiting news searches" in response.json()["detail"]


def test_news_article_generates_business_drafts(brandpulse_client, monkeypatch):
    async def fake_fetch_article_text(_url):
        return (
            "The seasonal monsoon rain is expected to arrive early this year. "
            "Infrastructure teams and drivers are reviewing their preparation "
            "as the region gets ready for changing weather conditions."
        )

    monkeypatch.setattr(brandpulse_service, "fetch_article_text", fake_fetch_article_text)

    response = brandpulse_client.post(
        "/api/v1/brandpulse/news/generate",
        json={
            "title": "Early monsoon update",
            "source_url": "https://news.example/monsoon",
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "processed"
    assert {draft["business_id"] for draft in response.json()["drafts"]} == {"ceat", "kec"}


def test_similar_approved_examples_are_passed_to_draft_writer(brandpulse_client, monkeypatch):
    seen_references = {}

    async def fake_find_similar_approved_drafts(*, business_id, **_kwargs):
        return [{"draft_text": f"Approved example for {business_id}", "similarity_score": 0.82}]

    async def fake_generate_linkedin_post(business, **kwargs):
        seen_references[business.business_id] = kwargs["similar_references"]
        return f"New draft for {business.name}"

    monkeypatch.setattr(
        brandpulse_service, "find_similar_approved_drafts", fake_find_similar_approved_drafts
    )
    monkeypatch.setattr(brandpulse_service, "generate_linkedin_post", fake_generate_linkedin_post)

    response = brandpulse_client.post(
        "/api/v1/brandpulse/stories",
        json={
            "title": "Monsoon rain and power transmission readiness",
            "content": "Road teams and power infrastructure are preparing for seasonal rain.",
        },
    )

    assert response.status_code == 200
    assert seen_references["ceat"][0]["similarity_score"] == 0.82
    assert seen_references["kec"][0]["draft_text"] == "Approved example for kec"


def test_approval_sync_runs_after_sqlite_commit(brandpulse_client, monkeypatch):
    created = brandpulse_client.post(
        "/api/v1/brandpulse/stories",
        json={
            "title": "Road safety and monsoon rain",
            "content": "Drivers are preparing for rain and road safety conditions.",
        },
    )
    draft_id = created.json()["drafts"][0]["draft_id"]
    observed_statuses = []

    async def check_approved_draft(session):
        draft = await session.get(Draft, draft_id)
        observed_statuses.append(draft.status)

    monkeypatch.setattr(brandpulse_service, "sync_approved_drafts", check_approved_draft)

    approved = brandpulse_client.patch(
        f"/api/v1/brandpulse/drafts/{draft_id}/review",
        json={"action": "approve", "reviewer": "Pilot reviewer"},
    )

    assert approved.status_code == 200
    assert observed_statuses == ["approved"]


def test_chroma_sync_indexes_only_approved_drafts(brandpulse_client, monkeypatch, tmp_path):
    approved_story = brandpulse_client.post(
        "/api/v1/brandpulse/stories",
        json={
            "title": "Road safety and monsoon rain",
            "content": "Drivers are preparing for rain and road safety conditions.",
        },
    ).json()
    pending_story = brandpulse_client.post(
        "/api/v1/brandpulse/stories",
        json={
            "title": "Power transmission during monsoon",
            "content": "Power infrastructure teams prepare for seasonal monsoon rain.",
        },
    ).json()
    approved_id = approved_story["drafts"][0]["draft_id"]
    brandpulse_client.patch(
        f"/api/v1/brandpulse/drafts/{approved_id}/review",
        json={"action": "approve", "reviewer": "Pilot reviewer"},
    )
    upserted = []

    class FakeCollection:
        ids = set()

        def get(self, *, include):
            assert include == ["metadatas"]
            return {"ids": list(self.ids)}

        def upsert(self, **kwargs):
            upserted.append(kwargs)
            self.ids.update(kwargs["ids"])

    collection = FakeCollection()
    monkeypatch.setattr(brandpulse_vectors, "_configured_path", lambda: str(tmp_path))
    monkeypatch.setattr(brandpulse_vectors, "_get_collection", lambda _path: collection)

    async def sync():
        async with db_base.AsyncSessionLocal() as session:
            await brandpulse_vectors.sync_approved_drafts(session)

    asyncio.run(sync())

    assert [row["ids"][0] for row in upserted] == [approved_id]
    assert "Approved LinkedIn post:" in upserted[0]["documents"][0]
    assert upserted[0]["metadatas"][0]["business_id"] == approved_story["drafts"][0]["business_id"]
    assert pending_story["drafts"][0]["draft_id"] not in collection.ids
