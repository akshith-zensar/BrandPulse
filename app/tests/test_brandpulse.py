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

    monkeypatch.setattr(brandpulse_service, "generate_linkedin_post", fake_generate_linkedin_post)
    monkeypatch.setattr(brandpulse_vectors, "_get_collection", lambda path: None)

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


def test_poster_requires_approved_draft(brandpulse_client):
    from io import BytesIO
    from PIL import Image

    root = "/api/v1/brandpulse"
    story = brandpulse_client.post(f"{root}/stories", json={
        "title": "Monsoon road conditions",
        "content": "Rain is expected on roads as the monsoon reaches Kerala early.",
    }).json()
    url = f"{root}/drafts/{story['drafts'][0]['draft_id']}"
    payload = {"headline": "Ready for rain?", "background": "template"}
    assert brandpulse_client.post(f"{url}/poster", json=payload).status_code == 409
    assert brandpulse_client.patch(f"{url}/review", json={"action": "approve"}).is_success
    response = brandpulse_client.post(f"{url}/poster", json=payload)
    assert response.headers["content-type"] == "image/png"
    assert Image.open(BytesIO(response.content)).size == (1080, 1080)
    payload["headline"] = "   "
    assert brandpulse_client.post(f"{url}/poster", json=payload).status_code == 422


ROOT = "/api/v1/brandpulse"


def resource(client, team, kind, content, **kwargs):
    return client.post(f"{ROOT}/writing/{team}/library", json={
        "reviewer": "Test reviewer", "confirmed": True, "kind": kind, "content": content,
        "source": "Test fixture", **kwargs,
    })


def test_approval_does_not_opt_in_and_reuse_is_scoped(brandpulse_client):
    client = brandpulse_client
    created = client.post(f"{ROOT}/stories", json={
        "title": "Tyre checks", "content": "A tyre inspection event invites drivers to check the tread depth."
    }).json()
    assert [d["business_id"] for d in created["drafts"]] == ["ceat"]
    uid = created["drafts"][0]["draft_id"]
    copy = "Driver tyre safety and tread checks"
    assert resource(client, "ceat", "example", copy, draft_id=uid).status_code == 409
    assert client.patch(f"{ROOT}/drafts/{uid}/review", json={"action":"approve", "draft_text":copy}).is_success
    assert not client.get(f"{ROOT}/writing/ceat").json()["entries"]
    assert resource(client, "kec", "example", copy, draft_id=uid).status_code == 409
    assert resource(client, "ceat", "example", copy, draft_id=uid).is_success
    url = f"{ROOT}/writing/ceat/stories/{created['story_id']}"
    assert client.put(url,json={"issue":"Wrong match"}).is_success
    assert client.put(url.replace("ceat","kec"),json={"issue":"Missed business"}).is_success
    assert client.get(f"{ROOT}/overview").json()["stories"][0]["flags"] == {
        "ceat":"Wrong match", "kec":"Missed business"
    }


def test_versioned_guide_examples_and_verified_facts(brandpulse_client):
    client = brandpulse_client
    assert resource(client,"ceat","guide","Write to families").is_success
    assert resource(client,"ceat","guide","New guide",version=1).is_success
    assert resource(client,"ceat","guide","Stale guide",version=1).status_code == 409
    row = resource(client,"ceat","example","Tyre safety for a rainy drive").json()
    assert resource(client,"kec","example","Tyre safety outside the business").is_success
    assert resource(client,"ceat","fact","Tyre safety facts", expires="2000-01-01").status_code == 422
    assert resource(client,"ceat","fact","Tyre safety campaign", expires="2099-12-31").is_success

    def new_story(number):
        return client.post(f"{ROOT}/stories",json={
            "title":"Tyre safety", "content":f"Tyre safety information is available for all drivers in district {number}."
        }).json()["drafts"][0]["writing"]

    before = new_story(1)
    assert before["method"] == "Keywords"
    assert [e["entry_id"] for e in before["examples"]] == [row["entry_id"]]
    assert before["facts"][0]["content"] == "Tyre safety campaign"
    assert before["guide"] == "New guide" and before["guide_version"] == 2
    assert client.delete(f"{ROOT}/writing/ceat/library/{row['entry_id']}/1").is_success
    assert not new_story(2)["examples"]
    assert client.get(f"{ROOT}/overview").json()["drafts"][-1]["writing"] == before


@pytest.mark.parametrize("key",["ceat","kec","zensar","raychem"])
def test_library_without_baseline_review(brandpulse_client, key):
    path = f"{ROOT}/writing/{key}"
    workspace = brandpulse_client.get(path).json()
    assert set(workspace) == {"name", "starter", "entries"}
    assert workspace["starter"]
    assert brandpulse_client.post(path+"/cases/1/baseline").status_code == 404
    assert brandpulse_client.put(path+"/cases/1/assessment").status_code == 404
    assert brandpulse_client.post(path+"/cases/1/compare").status_code == 404


def test_guided_writer_keeps_late_correction(brandpulse_client):
    result = brandpulse_client.post(f"{ROOT}/stories", json={
        "title": "Tyre inspection schedule",
        "content": "Tyre inspections may start in April. " + "Local report. " * 1100
                   + "Correction: tyre inspections may start in June.",
    }).json()
    assert "Correction:" in result["drafts"][0]["writing"]["passages"]


def test_full_text_safety_and_no_headline_only(brandpulse_client):
    text = "A new tyre awareness event for drivers is planned next month"
    for content in [text, text + (" local details" * 1400) + " fatalities reported"]:
        result = brandpulse_client.post(f"{ROOT}/stories",json={"title":text,"content":content}).json()
        assert result["status"] == "stopped"
        assert not result["drafts"]



def test_business_angles_and_ambiguous_terms(brandpulse_client):
    client = brandpulse_client
    skipped = client.post(f"{ROOT}/stories", json={
        "title":"The power of storytelling", "content":"A literary festival explores the power of words in a short poetry reading."
    }).json()
    assert skipped["status"] == "no_match"
    result = client.post(f"{ROOT}/stories", json={
        "title":"Grid consultation", "content":"The power grid project includes infrastructure planning and electrical substations."
    }).json()
    assert {r["business_id"] for r in result["drafts"]} == {"kec","raychem"}
    assert len({r["writing"]["angle"] for r in result["drafts"]}) == 2
