from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

import services.brandpulse_ai as brandpulse_ai
from db.models import BusinessUnit


def test_linkedin_post_is_generated_through_langgraph(monkeypatch):
    class FakeLLM:
        async def ainvoke(self, messages):
            assert len(messages) == 2
            return SimpleNamespace(content="A thoughtful LinkedIn post. #BrandPulse")

    def fake_get_llm(**kwargs):
        assert kwargs == {"max_tokens": 700, "streaming": False}
        return FakeLLM()

    monkeypatch.setattr(brandpulse_ai, "ensure_ai_configured", lambda: None)
    monkeypatch.setattr(brandpulse_ai, "get_llm", fake_get_llm)
    business = BusinessUnit(
        business_id="ceat",
        name="CEAT",
        tone_guidance="Clear and consumer-friendly.",
        topics=["monsoon"],
    )

    result = asyncio.run(
        brandpulse_ai.generate_linkedin_post(
            business,
            story_title="Monsoon season update",
            story_url="https://news.example/monsoon",
            article_text="The article provides verified details about the monsoon season.",
        )
    )

    assert result == "A thoughtful LinkedIn post. #BrandPulse"


def test_groq_rate_limit_is_reported_without_hiding_the_cause(monkeypatch):
    class RateLimitError(RuntimeError):
        status_code = 429

    class FakeLLM:
        async def ainvoke(self, _messages):
            assert len(_messages) == 2
            raise RateLimitError("upstream details are intentionally not exposed")

    def fake_get_llm(**_kwargs):
        assert _kwargs == {"max_tokens": 700, "streaming": False}
        return FakeLLM()

    monkeypatch.setattr(brandpulse_ai, "ensure_ai_configured", lambda: None)
    monkeypatch.setattr(brandpulse_ai, "get_llm", fake_get_llm)
    business = BusinessUnit(
        business_id="ceat",
        name="CEAT",
        tone_guidance="Clear and consumer-friendly.",
        topics=["monsoon"],
    )

    with pytest.raises(brandpulse_ai.AIDraftError, match="rate-limiting requests"):
        asyncio.run(
            brandpulse_ai.generate_linkedin_post(
                business,
                story_title="Monsoon season update",
                story_url=None,
                article_text="The article provides verified details about the monsoon season.",
            )
        )


def test_approved_examples_guide_style_but_not_facts(monkeypatch):
    seen_messages = []

    class FakeLLM:
        async def ainvoke(self, messages):
            seen_messages.extend(messages)
            return SimpleNamespace(content="A new post grounded in this article.")

    monkeypatch.setattr(brandpulse_ai, "ensure_ai_configured", lambda: None)
    monkeypatch.setattr(brandpulse_ai, "get_llm", lambda **_kwargs: FakeLLM())
    business = BusinessUnit(
        business_id="ceat",
        name="CEAT",
        tone_guidance="Clear and consumer-friendly.",
        topics=["road"],
    )

    result = asyncio.run(
        brandpulse_ai.generate_linkedin_post(
            business,
            story_title="A new road safety project",
            story_url=None,
            article_text="The article says local roads will be improved.",
            similar_references=[
                {
                    "draft_text": "An approved example post.",
                    "similarity_score": 0.81,
                }
            ],
        )
    )

    assert result == "A new post grounded in this article."
    assert "Approved example 1" in seen_messages[1].content
    assert "An approved example post." in seen_messages[1].content
    assert "The current article is the only source of facts." in seen_messages[0].content
