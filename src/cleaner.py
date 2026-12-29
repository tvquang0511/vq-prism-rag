"""HTML to clean Markdown normalizer."""

from dataclasses import dataclass
import re
from typing import Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from markdownify import markdownify as md

from src.scraper import RawArticle

UNWANTED_TAGS = ("script", "style", "iframe", "nav", "aside", "footer", "noscript")
AD_CLASS_PATTERN = re.compile(r"(^|[-_\s])(ad|ads|advert|advertisement|banner|cookie|promo)([-_\s]|$)", re.IGNORECASE)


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


def _extract_code_language(el: Tag) -> Optional[str]:
    """Extract code block language from class names like `language-python`."""
    candidates = [el]
    code_child = el.find("code")
    if isinstance(code_child, Tag):
        candidates.append(code_child)

    for node in candidates:
        classes = node.get("class") or []
        if isinstance(classes, str):
            classes = classes.split()
        for cls in classes:
            match = re.match(r"^(?:language|lang)-([a-zA-Z0-9_+-]+)$", cls)
            if match:
                return match.group(1).lower()
    return None


def _resolve_url(raw_url: str, base_url: str) -> str:
    """Resolve a relative URL against `base_url`, preserving special schemes/anchors."""
    cleaned = raw_url.strip()
    if not cleaned or cleaned.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
        return cleaned
    return urljoin(f"{base_url.rstrip('/')}/", cleaned)


def clean_html_to_markdown(html: str, base_url: str) -> str:
    """Clean raw HTML and convert it into normalized Markdown.

    - Strips scripts, styles, iframes, nav/footer/aside, and obvious ad containers.
    - Resolves relative href/src URLs to absolute URLs using `base_url`.
    - Preserves ATX headings (#, ##, ...) and fenced code blocks.
    """
    if not html or not html.strip():
        return ""

    soup = BeautifulSoup(html, "html.parser")

    for tag in soup.find_all(UNWANTED_TAGS):
        tag.decompose()

    for tag in list(soup.find_all(True)):
        if tag.attrs is None:
            continue
        classes = " ".join(tag.get("class", [])) if isinstance(tag.get("class"), list) else str(tag.get("class", ""))
        el_id = str(tag.get("id", ""))
        if (classes and AD_CLASS_PATTERN.search(classes)) or (el_id and AD_CLASS_PATTERN.search(el_id)):
            tag.decompose()

    for anchor in soup.find_all("a", href=True):
        anchor["href"] = _resolve_url(str(anchor["href"]), base_url)

    for img in soup.find_all("img", src=True):
        img["src"] = _resolve_url(str(img["src"]), base_url)

    markdown_text = md(
        str(soup),
        heading_style="ATX",
        bullets="-",
        code_language_callback=_extract_code_language,
    )

    # Normalize line endings, trim trailing whitespace per line, and collapse blank lines.
    lines = [line.rstrip() for line in markdown_text.replace("\r\n", "\n").split("\n")]
    normalized = "\n".join(lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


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
