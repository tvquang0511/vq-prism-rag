"""Zendesk Help Center API scraper."""

from dataclasses import dataclass
import logging
import time
from typing import List, Optional

import requests

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 30
MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 2.0


@dataclass(frozen=True)
class RawArticle:
    article_id: int
    title: str
    html_url: str
    updated_at: str
    body_html: str


def _get_json_with_retry(
    session: requests.Session,
    url: str,
    params: Optional[dict] = None,
    timeout: int = DEFAULT_TIMEOUT_SECONDS,
) -> dict:
    """Perform a GET request with exponential backoff on HTTP 429/5xx errors."""
    last_error: Optional[Exception] = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = session.get(url, params=params, timeout=timeout)
            if response.status_code == 429 or response.status_code >= 500:
                retry_after = response.headers.get("Retry-After")
                delay = (
                    float(retry_after)
                    if retry_after and retry_after.isdigit()
                    else RETRY_BACKOFF_SECONDS * (2 ** (attempt - 1))
                )
                logger.warning(
                    "HTTP %d from %s (attempt %d/%d); retrying in %.1fs",
                    response.status_code,
                    url,
                    attempt,
                    MAX_RETRIES,
                    delay,
                )
                if attempt < MAX_RETRIES:
                    time.sleep(delay)
                    continue
            response.raise_for_status()
            return response.json()
        except requests.RequestException as exc:
            last_error = exc
            if attempt < MAX_RETRIES:
                delay = RETRY_BACKOFF_SECONDS * (2 ** (attempt - 1))
                logger.warning(
                    "Request error on %s (attempt %d/%d): %s; retrying in %.1fs",
                    url,
                    attempt,
                    MAX_RETRIES,
                    exc,
                    delay,
                )
                time.sleep(delay)
            else:
                break
    raise RuntimeError(f"Failed to fetch {url} after {MAX_RETRIES} attempts") from last_error


def fetch_articles(
    base_url: str,
    limit: int = 40,
    extra_search_queries: tuple[str, ...] = (),
) -> List[RawArticle]:
    """Fetch published, non-empty articles from the Zendesk Help Center API."""
    if limit <= 0 and not extra_search_queries:
        return []

    articles: List[RawArticle] = []
    seen_ids: set[int] = set()
    skipped_empty_or_draft = 0

    next_url: Optional[str] = (
        f"{base_url.rstrip('/')}/api/v2/help_center/en-us/articles.json"
    )
    params: Optional[dict] = {"per_page": min(max(limit, 30), 100)}

    session = requests.Session()
    session.headers.update(
        {
            "Accept": "application/json",
            "User-Agent": "vq-prism-rag/1.0 (+https://github.com/tvquang0511/vq-prism-rag)",
        }
    )

    try:
        while next_url and len(articles) < limit:
            payload = _get_json_with_retry(session, next_url, params=params)
            # Subsequent pages already carry query parameters in `next_page`.
            params = None

            page_articles = payload.get("articles", [])
            if not page_articles:
                break

            for item in page_articles:
                if len(articles) >= limit:
                    break

                if item.get("draft", False):
                    skipped_empty_or_draft += 1
                    logger.debug("Skipping draft article id=%s", item.get("id"))
                    continue

                body_html = (item.get("body") or "").strip()
                if not body_html:
                    skipped_empty_or_draft += 1
                    logger.warning(
                        "Skipping empty-body article id=%s (%s)",
                        item.get("id"),
                        item.get("title"),
                    )
                    continue

                article_id = int(item["id"])
                if article_id in seen_ids:
                    continue
                seen_ids.add(article_id)

                articles.append(
                    RawArticle(
                        article_id=article_id,
                        title=(item.get("title") or "Untitled").strip(),
                        html_url=(item.get("html_url") or "").strip(),
                        updated_at=(item.get("updated_at") or "").strip(),
                        body_html=body_html,
                    )
                )

            next_url = payload.get("next_page")

        # Optionally supplement with targeted Zendesk Help Center searches
        search_url = f"{base_url.rstrip('/')}/api/v2/help_center/articles/search.json"
        for query in extra_search_queries:
            payload = _get_json_with_retry(
                session, search_url, params={"query": query, "per_page": 5}
            )
            for item in payload.get("results", []):
                if item.get("draft", False):
                    continue
                body_html = (item.get("body") or "").strip()
                if not body_html:
                    continue
                article_id = int(item["id"])
                if article_id in seen_ids:
                    continue
                seen_ids.add(article_id)
                articles.append(
                    RawArticle(
                        article_id=article_id,
                        title=(item.get("title") or "Untitled").strip(),
                        html_url=(item.get("html_url") or "").strip(),
                        updated_at=(item.get("updated_at") or "").strip(),
                        body_html=body_html,
                    )
                )
    finally:
        session.close()

    logger.info(
        "Fetched %d published articles from Zendesk API (skipped %d draft/empty)",
        len(articles),
        skipped_empty_or_draft,
    )
    return articles
