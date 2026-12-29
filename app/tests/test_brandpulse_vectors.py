from __future__ import annotations

import asyncio

import services.brandpulse_vectors as brandpulse_vectors


def test_similarity_lookup_is_business_scoped_and_filters_weak_results(monkeypatch):
    calls = {}

    class FakeCollection:
        def count(self):
            return 2

        def query(self, **kwargs):
            calls.update(kwargs)
            return {
                "metadatas": [[
                    {"story_title": "Road safety", "draft_text": "Approved road post", "source_url": ""},
                    {"story_title": "Energy update", "draft_text": "Unrelated post", "source_url": ""},
                ]],
                "distances": [[0.2, 0.7]],
            }

    monkeypatch.setattr(brandpulse_vectors, "_get_collection", lambda _path: FakeCollection())

    results = asyncio.run(
        brandpulse_vectors.find_similar_approved_drafts(
            business_id="ceat",
            story_title="Road safety",
            article_text="A new road safety project.",
        )
    )

    assert calls["where"] == {"business_id": "ceat"}
    assert results == [
        {
            "story_title": "Road safety",
            "draft_text": "Approved road post",
            "source_url": "",
            "similarity_score": 0.8,
        }
    ]
