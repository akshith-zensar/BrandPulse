"""Tavily recent-news search connector."""
from __future__ import annotations

import json
import ssl
from urllib.parse import urlparse

import httpx
import truststore

from shared.config import get_settings

TAVILY_SEARCH_ENDPOINT = "https://api.tavily.com/search"
SEARCH_TIMEOUT = httpx.Timeout(25.0, connect=10.0)
SEARCH_QUERY = (
    "latest India news about monsoon, rain, tyres and vehicles, road safety, roads and "
    "transport, power and energy infrastructure, electrical cables and grids, artificial "
    "intelligence, software, cybersecurity and digital transformation"
)


class NewsSearchError(RuntimeError):
    """Raised when Tavily cannot provide usable recent-news results."""


class NewsSearchRateLimitError(NewsSearchError):
    """Raised when Tavily temporarily rate-limits search requests."""


def _normalize_articles(results: list[object], max_results: int) -> list[dict[str, str]]:
    articles: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for item in results:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        source_url = str(item.get("url") or "").strip()
        parsed = urlparse(source_url)
        if (
            not title
            or not source_url
            or source_url in seen_urls
            or parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username
            or parsed.password
        ):
            continue

        seen_urls.add(source_url)
        articles.append(
            {
                "title": title[:500],
                "source_url": source_url,
                "publisher": parsed.hostname.removeprefix("www.")[:200],
                "published_at": str(item.get("published_date") or ""),
                "summary": str(item.get("content") or "")[:1200],
            }
        )
        if len(articles) >= max_results:
            break
    return articles


async def search_latest_news(max_results: int = 8) -> list[dict[str, str]]:
    api_key = get_settings().tavily_api_key
    if not api_key:
        raise NewsSearchError("Set TAVILY_API_KEY in app/.env to search for recent news.")

    payload = {
        "api_key": api_key,
        "query": SEARCH_QUERY,
        "topic": "news",
        "search_depth": "basic",
        "time_range": "day",
        "max_results": max_results,
        "include_published_date": True,
        "filter_by_published_date": True,
        "include_answer": False,
        "include_raw_content": False,
    }
    try:
        async with httpx.AsyncClient(
            timeout=SEARCH_TIMEOUT,
            verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT),
        ) as client:
            response = await client.post(TAVILY_SEARCH_ENDPOINT, json=payload)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 401:
            message = "Tavily rejected the API key. Verify TAVILY_API_KEY in app/.env."
        elif exc.response.status_code == 429:
            raise NewsSearchRateLimitError(
                "Tavily is rate-limiting news searches or the account has reached its quota. "
                "Wait and retry, or check usage and limits in Tavily."
            ) from exc
        else:
            message = f"Tavily news search failed (HTTP {exc.response.status_code}). Try again later."
        raise NewsSearchError(message) from exc
    except (httpx.HTTPError, json.JSONDecodeError) as exc:
        raise NewsSearchError(
            "Could not connect to Tavily news search. Check internet access and try again."
        ) from exc

    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise NewsSearchError("Tavily returned an unexpected news-search response.")
    return _normalize_articles(data["results"], max_results)
