"""Approved draft retrieval with a database fallback when Chroma cannot load."""
from __future__ import annotations

import asyncio
import logging
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Any

from services.writing import active, terms
from shared.config import get_settings

COLLECTION_NAME = "curated_posts_v1"
MAX_REFERENCES = 3
MAX_COSINE_DISTANCE = 0.4


class ChromaStoreError(RuntimeError):
    """Raised when an approved-draft Chroma operation fails."""


def _configured_path() -> str:
    path = Path(get_settings().chroma_path).expanduser()
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[1] / path
    return str(path.resolve())


@lru_cache(maxsize=4)
def _get_collection(path: str) -> Any:
    try:
        import chromadb
        from chromadb.config import Settings as ChromaSettings
    except ImportError as exc:
        logging.getLogger(__name__).warning(
            "Chroma unavailable (%s). Using keyword search on approved drafts until restart.", exc
        )
        return None

    client = chromadb.PersistentClient(
        path=path,
        settings=ChromaSettings(anonymized_telemetry=False),
    )
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def _semantic_scores(key, posts, queries):
    """SQL controls eligibility. An older Chroma index can never return retired text."""
    collection = _get_collection(_configured_path())
    if collection is None:
        return None
    where = {"business_id": key}
    stored = set(collection.get(where=where, include=[])["ids"])
    stale = stored - posts.keys()
    if stale:
        collection.delete(ids=list(stale))
    missing = list(posts.keys() - stored)
    if missing:
        collection.upsert(
            ids=missing,
            documents=[posts[uid].content for uid in missing],
            metadatas=[where for _ in missing],
        )
    if not posts or not queries:
        return {}
    scores = {}
    result = collection.query(query_texts=queries, n_results=min(8, len(posts)),
                              where=where, include=["distances"])
    for ids, distances in zip(result["ids"], result["distances"]):
        for uid, distance in zip(ids, distances):
            if uid in posts and distance <= MAX_COSINE_DISTANCE:
                scores[uid] = max(scores.get(uid, 0), 1 - distance)
    return scores


async def find_similar_approved_drafts(*, business_id, story_title, article_text, rows, context):
    posts = {f"{r.entry_id}:{r.version}": r for r in rows
             if r.kind == "example" and r.business_id == business_id and active(r)}
    if not posts:
        context["method"] = "Guide only"
        return []
    # Search every passage, then combine exact matches with semantic ranking.
    blocks = [article_text[i:i+950] for i in range(0, len(article_text), 900)]
    queries = [f"{story_title}\n{block}" for block in blocks]
    try:
        scores = await asyncio.to_thread(
            _semantic_scores, business_id, posts, queries
        )
    except Exception as exc:
        logging.getLogger(__name__).warning("Semantic search failed. Using keywords (%s).", type(exc).__name__)
        scores = None
    context["method"] = "Keywords" if scores is None else "Keywords + Chroma"
    token_sets = [terms(q) for q in queries]
    ranked = []
    for uid, row in posts.items():
        words = terms(row.content)
        best = 0
        for query in token_sets:
            common = words & query
            exact = any(any(c.isdigit() for c in token) and not token.isnumeric() for token in common)
            if exact or len(common) >= 2 or (common and len(words) <= 5):
                overlap = len(common) / max(1, len(words) * len(query)) ** .5
                if exact or overlap >= .08:
                    best = max(best, .95 if exact else overlap)
        semantic = (scores or {}).get(uid, 0)
        if best or semantic:
            ranked.append((min(1, max(best, semantic) + .2 * min(best, semantic)), row))
    selected = []
    for score, row in sorted(ranked, key=lambda item: item[0], reverse=True):
        if any(SequenceMatcher(None, row.content.casefold(), ref["draft_text"].casefold()).ratio() > .85
               for ref in selected):
            continue
        selected.append({"entry_id": row.entry_id, "version": row.version, "source": row.source,
                         "draft_text": row.content, "similarity_score": round(score, 3)})
        if len(selected) == MAX_REFERENCES:
            break
    return selected
