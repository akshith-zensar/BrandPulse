"""Guarded public article-text extraction."""
from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
import ssl
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx
import truststore

ARTICLE_TIMEOUT = httpx.Timeout(18.0, connect=8.0)
MAX_ARTICLE_BYTES = 2_000_000
MAX_ARTICLE_CHARS = 50_000
MIN_ARTICLE_CHARS = 250
_TLS_CONTEXT = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


class ArticleTextError(RuntimeError):
    """Raised when an article cannot be safely fetched or read."""


class _PageTextParser(HTMLParser):
    _IGNORED = {"script", "style", "noscript", "svg", "nav", "footer", "header", "aside"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._ignored_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._IGNORED:
            self._ignored_depth += 1
        elif tag in {"p", "h1", "h2", "h3", "br", "li"} and not self._ignored_depth:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._IGNORED and self._ignored_depth:
            self._ignored_depth -= 1
        elif tag in {"p", "h1", "h2", "h3", "li"} and not self._ignored_depth:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._ignored_depth:
            self.parts.append(data)


def _article_text(markup: str) -> str:
    parser = _PageTextParser()
    parser.feed(markup)
    text = re.sub(r"[ \t\r\f\v]+", " ", "".join(parser.parts))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text


async def _validate_public_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ArticleTextError("The news result does not contain a valid web link.")
    if parsed.username or parsed.password or parsed.port not in {None, 80, 443}:
        raise ArticleTextError("The news result uses an unsupported web address.")

    hostname = parsed.hostname.rstrip(".").lower()
    if hostname == "localhost" or hostname.endswith((".localhost", ".local")):
        raise ArticleTextError("The news result does not point to a public website.")

    try:
        direct_ip = ipaddress.ip_address(hostname)
        addresses = [direct_ip]
    except ValueError:
        try:
            records = await asyncio.to_thread(
                socket.getaddrinfo, hostname, parsed.port or (443 if parsed.scheme == "https" else 80)
            )
        except OSError as exc:
            raise ArticleTextError("The article website could not be reached.") from exc
        addresses = [ipaddress.ip_address(record[4][0]) for record in records]

    if not addresses or any(not address.is_global for address in addresses):
        raise ArticleTextError("The news result does not point to a public website.")
    return url


async def fetch_article_text(url: str) -> str:
    safe_url = await _validate_public_url(url)
    try:
        async with httpx.AsyncClient(
            timeout=ARTICLE_TIMEOUT,
            verify=_TLS_CONTEXT,
            follow_redirects=False,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; BrandPulsePilot/1.0)",
                "Accept": "text/html, text/plain;q=0.9",
            },
        ) as client:
            async with client.stream("GET", safe_url) as response:
                if 300 <= response.status_code < 400:
                    raise ArticleTextError(
                        "This publisher redirected the article. Open the source link and paste its text instead."
                    )
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").lower()
                if not any(kind in content_type for kind in ("text/html", "application/xhtml+xml", "text/plain")):
                    raise ArticleTextError("This publisher did not provide readable article text.")
                content_length = response.headers.get("content-length")
                if content_length and int(content_length) > MAX_ARTICLE_BYTES:
                    raise ArticleTextError("The article page is too large to read automatically.")
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > MAX_ARTICLE_BYTES:
                        raise ArticleTextError("The article page is too large to read automatically.")
                    chunks.append(chunk)
                markup = b"".join(chunks).decode(response.encoding or "utf-8", errors="replace")
    except ArticleTextError:
        raise
    except httpx.HTTPError as exc:
        raise ArticleTextError(
            "Could not read the article page. Open the source link and paste its text instead."
        ) from exc

    if "text/plain" in content_type:
        text = re.sub(r"\s+", " ", markup).strip()
    else:
        text = _article_text(markup)
    if len(text) > MAX_ARTICLE_CHARS:
        raise ArticleTextError("Article exceeds 50,000 characters. Paste a shorter, complete article.")
    if len(text) < MIN_ARTICLE_CHARS:
        raise ArticleTextError(
            "The publisher did not expose enough article text. Open the source link and paste its text instead."
        )
    return text
