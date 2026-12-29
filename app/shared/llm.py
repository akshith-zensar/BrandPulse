"""Shared LLM factory — returns the configured Groq chat model."""
from __future__ import annotations

import ssl

import httpx
from langchain_groq import ChatGroq
import truststore

from shared.config import get_settings


def get_llm(max_tokens: int = 512, streaming: bool = True) -> ChatGroq:
    settings = get_settings()
    return ChatGroq(
        model=settings.groq_model,
        api_key=settings.groq_api_key,
        max_tokens=max_tokens,
        streaming=streaming,
        http_async_client=httpx.AsyncClient(
            verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ),
    )
