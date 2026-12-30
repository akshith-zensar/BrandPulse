from __future__ import annotations

import asyncio
from types import SimpleNamespace

import httpx

import ingestion.connectors.tavily_news as tavily_news


def test_search_latest_news_uses_recent_news_filters(monkeypatch):
    captured_payload = {}

    class FakeAsyncClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, *, json):
            captured_payload.update(json)
            request = httpx.Request("POST", url)
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "title": "Monsoon update",
                            "url": "https://www.publisher.example/news/monsoon",
                            "published_date": "2026-12-28T08:30:00Z",
                        }
                    ]
                },
                request=request,
            )

    monkeypatch.setattr(tavily_news, "get_settings", lambda: SimpleNamespace(tavily_api_key="test-key"))
    monkeypatch.setattr(tavily_news.httpx, "AsyncClient", FakeAsyncClient)

    articles = asyncio.run(tavily_news.search_latest_news(max_results=3))

    assert captured_payload["topic"] == "news"
    assert "tyres" in captured_payload["query"].casefold()
    assert "artificial intelligence" in captured_payload["query"].casefold()
    assert "electrical cables" in captured_payload["query"].casefold()
    assert "cybersecurity" in captured_payload["query"].casefold()
    assert captured_payload["time_range"] == "day"
    assert captured_payload["filter_by_published_date"] is True
    assert captured_payload["max_results"] == 3
    assert articles[0]["publisher"] == "publisher.example"
    assert articles[0]["published_at"] == "2026-12-28T08:30:00Z"


def test_search_latest_news_requires_tavily_key(monkeypatch):
    monkeypatch.setattr(tavily_news, "get_settings", lambda: SimpleNamespace(tavily_api_key=""))

    try:
        asyncio.run(tavily_news.search_latest_news())
    except tavily_news.NewsSearchError as error:
        assert "TAVILY_API_KEY" in str(error)
    else:
        raise AssertionError("Search without a Tavily key should fail explicitly.")
