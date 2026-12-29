"""HTML to clean Markdown normalizer."""

from dataclasses import dataclass
import re

from src.scraper import RawArticle


@dataclass(frozen=True)
class CleanedArticle:
    article_id: int
    slug: str
    title: str
    html_url: str
    updated_at: str
    markdown: str


def slugify(text: str) -> str:
    """Convert an article title into a filesystem-safe slug."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return slug or "untitled"


def clean_html_to_markdown(html: str, base_url: str) -> str:
    """Clean raw HTML and convert it into normalized Markdown.

    TODO: Strip unwanted tags, resolve relative links against `base_url`,
    and convert using `markdownify` while preserving headings & code blocks.
    """
    raise NotImplementedError("clean_html_to_markdown is not implemented yet.")


def build_markdown_document(article: RawArticle, base_url: str) -> CleanedArticle:
    """Build a CleanedArticle with embedded metadata header."""
    body_md = clean_html_to_markdown(article.body_html, base_url)
    markdown = (
        f"# {article.title}\n\n"
        f"Article URL: {article.html_url}\n"
        f"Last Updated: {article.updated_at}\n\n"
        f"---\n\n"
        f"{body_md}\n"
    )
    return CleanedArticle(
        article_id=article.article_id,
        slug=slugify(article.title),
        title=article.title,
        html_url=article.html_url,
        updated_at=article.updated_at,
        markdown=markdown,
    )
