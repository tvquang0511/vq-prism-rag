"""Zendesk Help Center API scraper."""

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class RawArticle:
    article_id: int
    title: str
    html_url: str
    updated_at: str
    body_html: str


def fetch_articles(base_url: str, limit: int = 40) -> List[RawArticle]:
    """Fetch published articles from the Zendesk Help Center API.

    TODO: Implement paginated GET requests to
    `{base_url}/api/v2/help_center/en-us/articles.json`.
    """
    raise NotImplementedError("fetch_articles is not implemented yet.")
