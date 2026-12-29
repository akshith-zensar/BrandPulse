"""LangGraph + Groq drafting for reviewed, source-grounded LinkedIn posts."""
from __future__ import annotations

from typing import Any

from typing_extensions import NotRequired, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from db.models import BusinessUnit
from shared.config import get_settings
from shared.llm import get_llm


class LinkedInDraftState(TypedDict):
    business_name: str
    tone_guidance: str
    story_title: str
    story_url: str | None
    article_text: str
    similar_references: NotRequired[list[dict[str, Any]]]
    draft_text: NotRequired[str]


class AIConfigurationError(RuntimeError):
    """Raised when the app has no usable Groq configuration."""


class AIDraftError(RuntimeError):
    """Raised when the configured model fails to produce a draft."""


def _groq_error_message(error: Exception) -> str:
    status_code = getattr(error, "status_code", None)
    if status_code == 401:
        return "Groq rejected the API key. Verify GROQ_API_KEY in app/.env."
    if status_code == 403:
        return "Groq denied this request. Check the key's access and account status."
    if status_code == 404:
        return "Groq could not find the configured model. Check GROQ_MODEL in app/.env."
    if status_code == 429:
        return (
            "Groq is rate-limiting requests or the account has reached its quota. "
            "Wait and retry, or check usage and limits in GroqCloud."
        )
    if isinstance(status_code, int) and status_code >= 500:
        return f"Groq is temporarily unavailable (HTTP {status_code}). Try again shortly."
    if status_code == 400:
        return "Groq rejected the request. Check the configured model and request limits."
    return "Could not connect to Groq. Check internet access and try again."


def ensure_ai_configured() -> None:
    settings = get_settings()
    if not settings.groq_api_key:
        raise AIConfigurationError(
            "AI drafting is not configured. Set GROQ_API_KEY in app/.env, "
            "then restart the backend."
        )


async def generate_linkedin_post(
    business: BusinessUnit,
    *,
    story_title: str,
    story_url: str | None,
    article_text: str,
    similar_references: list[dict[str, Any]] | None = None,
) -> str:
    ensure_ai_configured()
    llm = get_llm(max_tokens=700, streaming=False)
    http_client = getattr(llm, "http_async_client", None)

    async def write_linkedin_post(state: LinkedInDraftState) -> dict[str, str]:
        references = state.get("similar_references", [])
        if references:
            reference_text = "\n\n".join(
                f"Approved example {index} "
                f"(similarity {reference['similarity_score']:.0%}):\n"
                f"{reference['draft_text']}"
                for index, reference in enumerate(references, start=1)
            )
        else:
            reference_text = "No similar approved post was found."
        prompt = [
            SystemMessage(
                content=(
                    "You are a careful marketing writer preparing a first-draft LinkedIn post "
                    "for human review. Write a polished, natural post of about 100-160 words. "
                    "Start with a clear, engaging opening; use short readable paragraphs; connect "
                    "the verified story to the business's audience; close with a thoughtful "
                    "question or useful call to action; and add 3-5 relevant hashtags. "
                    "Use only facts explicitly present in the supplied article. Do not invent "
                    "numbers, product performance, company actions, quotes, dates, or claims. "
                    "If the story does not support a business claim, leave it out. Do not mention "
                    "that you are an AI. If approved examples are provided, use them only as "
                    "guidance for structure and tone; do not copy their wording or use their "
                    "facts. The current article is the only source of facts. Return only the "
                    "post text, with no explanation."
                )
            ),
            HumanMessage(
                content=(
                    f"Business: {state['business_name']}\n"
                    f"Writing guidance: {state['tone_guidance']}\n"
                    f"Story headline: {state['story_title']}\n"
                    f"Source link: {state['story_url'] or 'Not provided'}\n\n"
                    f"Previously approved examples for this business:\n{reference_text}\n\n"
                    f"Article text:\n{state['article_text'][:12000]}"
                )
            ),
        ]
        response = await llm.ainvoke(prompt)
        content = response.content
        if isinstance(content, list):
            content = "\n".join(
                str(part.get("text", "")) if isinstance(part, dict) else str(part)
                for part in content
            )
        return {"draft_text": str(content).strip()}

    graph = StateGraph(LinkedInDraftState)
    graph.add_node("write_linkedin_post", write_linkedin_post)
    graph.add_edge(START, "write_linkedin_post")
    graph.add_edge("write_linkedin_post", END)
    try:
        result = await graph.compile().ainvoke(
            {
                "business_name": business.name,
                "tone_guidance": business.tone_guidance,
                "story_title": story_title,
                "story_url": story_url,
                "article_text": article_text,
                "similar_references": similar_references or [],
            }
        )
    except Exception as exc:
        raise AIDraftError(_groq_error_message(exc)) from exc
    finally:
        if http_client is not None:
            await http_client.aclose()

    draft = result.get("draft_text", "").strip()
    if not draft:
        raise AIDraftError("Groq returned an empty draft. Please try again.")
    return draft
