from types import SimpleNamespace

import pytest

from services import brandpulse_vectors as vectors


def entry(uid, content, **changes):
    payload = dict(entry_id=uid, version=1, kind="example", content=content, business_id="ceat",
                   status="approved", expires=None, source="Test post")
    return SimpleNamespace(**{**payload, **changes})


@pytest.mark.asyncio
async def test_scoped_hybrid_search_removes_stale_and_weak_examples(monkeypatch):
    class Collection:
        def get(self, where, include):
            assert where == {"business_id": "ceat"}
            return {"ids":["old:1"]}

        def delete(self, ids):
            assert ids == ["old:1"]

        def upsert(self, ids, **kwargs):
            assert set(ids) == {"good:1", "exact:1", "weak:1"}

        def query(self, **kwargs):
            assert kwargs["where"] == {"business_id":"ceat"}
            assert any("XT-900" in q for q in kwargs["query_texts"])
            return {"ids":[["old:1","good:1","weak:1"]], "distances":[[.01,.2,.85]]}

    monkeypatch.setattr(vectors,"_get_collection",lambda path: Collection())
    context = {}
    result = await vectors.find_similar_approved_drafts(
        business_id="ceat",story_title="Vehicle news",article_text="background " * 1400 + "XT-900",
        context=context, rows=[
            entry("good","Useful semantic match"),entry("exact","XT-900 information"),
            entry("weak","Unrelated example"),entry("wrong","XT-900",business_id="kec"),
            entry("retired","XT-900",status="retired"),entry("fact","XT-900",kind="fact"),
            entry("expired","XT-900",expires="2000-01-01"),
        ])
    assert [item["entry_id"] for item in result] == ["exact","good"]
    assert context["method"] == "Keywords + Chroma"


@pytest.mark.asyncio
async def test_keyword_search_skips_duplicates_and_unrelated_posts(monkeypatch):
    monkeypatch.setattr(vectors,"_get_collection",lambda path: None)
    rows = [entry(str(i),text) for i,text in enumerate([
        "tyre safety", "tyre safety!", "rainy road", "tyre inspection", "road safety", "cloud adoption"
    ])]
    for text, expected in [("tyre safety inspection on a rainy road",3),("software upgrade",0)]:
        found = await vectors.find_similar_approved_drafts(
            business_id="ceat",story_title="News",article_text=text,rows=rows,context={})
        assert len(found) == expected
        assert len([e for e in found if e["draft_text"].startswith("tyre safety")]) <= 1
