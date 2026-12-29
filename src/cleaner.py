"""HTML to clean Markdown normalizer with RAG-friendly post-processing."""

from dataclasses import dataclass
import re
from typing import Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from markdownify import markdownify as md

from src.scraper import RawArticle

UNWANTED_TAGS = ("script", "style", "iframe", "nav", "aside", "footer", "noscript", "form")
AD_CLASS_PATTERN = re.compile(
    r"(^|[-_\s])(ad|ads|advert|advertisement|banner|cookie|promo|related-articles)([-_\s]|$)",
    re.IGNORECASE,
)
RELATED_HEADING_PATTERN = re.compile(r"^\s*(related\s+articles|see\s+also)\s*$", re.IGNORECASE)
HEADING_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6")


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


def _remove_related_sections(soup: BeautifulSoup) -> None:
    """Strip trailing 'Related Articles' sections to prevent cross-article citation drift."""
    for heading in list(soup.find_all(HEADING_TAGS)):
        if not RELATED_HEADING_PATTERN.match(heading.get_text(" ", strip=True)):
            continue

        prev_el = heading.find_previous_sibling()
        if isinstance(prev_el, Tag) and prev_el.name == "hr":
            prev_el.decompose()

        sibling = heading.next_sibling
        while sibling is not None:
            next_sib = sibling.next_sibling
            if isinstance(sibling, Tag) and sibling.name in HEADING_TAGS:
                break
            if isinstance(sibling, Tag):
                sibling.decompose()
            else:
                sibling.extract()
            sibling = next_sib

        heading.decompose()


def _remove_anchor_toc(soup: BeautifulSoup) -> None:
    """Strip in-page `#anchor` table-of-contents lists that add token noise."""
    for list_el in list(soup.find_all(["ul", "ol"])):
        if list_el.find_parent(["ul", "ol"]) is not None:
            continue
        items = list_el.find_all("li", recursive=False)
        links = list_el.find_all("a")
        if len(items) < 2 or not links:
            continue
        if not all((a.get("href") or "").strip().startswith("#") for a in links):
            continue

        total_len = len(list_el.get_text(" ", strip=True))
        link_len = sum(len(a.get_text(" ", strip=True)) for a in links)
        if total_len > 0 and link_len >= total_len * 0.8:
            list_el.decompose()


def _normalize_callout_tables(soup: BeautifulSoup) -> None:
    """Convert single-column Zendesk callout tables (TIP/NOTE) into blockquotes."""
    for table in list(soup.find_all("table")):
        if table.find("table") is not None:
            continue
        rows = table.find_all("tr")
        if not rows:
            continue

        is_single_column = all(
            len(row.find_all(["td", "th"], recursive=False)) <= 1 for row in rows
        )
        if not is_single_column:
            continue

        blockquote = soup.new_tag("blockquote")
        has_text = False
        for row in rows:
            cell = row.find(["td", "th"], recursive=False)
            if cell is None or not cell.get_text(strip=True):
                continue
            has_text = True
            para = soup.new_tag("p")
            for child in list(cell.contents):
                para.append(child.extract())
            blockquote.append(para)

        if has_text:
            table.replace_with(blockquote)
        else:
            table.decompose()


def clean_html_to_markdown(html: str, base_url: str) -> str:
    """Clean raw HTML and convert it into normalized Markdown.

    - Strips scripts, styles, iframes, nav/footer/aside, ad blocks, anchor TOCs,
      and trailing 'Related Articles' sections.
    - Converts 1-column callout tables to blockquotes while keeping data tables.
    - Resolves relative href/src URLs to absolute URLs using `base_url`.
    - Preserves ATX headings (#, ##, ...) and fenced code blocks with language tags.
    """
    if not html or not html.strip():
        return ""

    soup = BeautifulSoup(html, "html.parser")

    for tag in soup.find_all(UNWANTED_TAGS):
        tag.decompose()

    for tag in list(soup.find_all(True)):
        if tag.attrs is None:
            continue
        classes = (
            " ".join(tag.get("class", []))
            if isinstance(tag.get("class"), list)
            else str(tag.get("class", ""))
        )
        el_id = str(tag.get("id", ""))
        if (classes and AD_CLASS_PATTERN.search(classes)) or (
            el_id and AD_CLASS_PATTERN.search(el_id)
        ):
            tag.decompose()

    _remove_related_sections(soup)
    _remove_anchor_toc(soup)
    _normalize_callout_tables(soup)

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

    lines = [line.rstrip() for line in markdown_text.replace("\r\n", "\n").split("\n")]
    normalized = "\n".join(lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


def inject_section_citations(
    markdown: str, article_url: str, min_words: int = 350
) -> str:
    """Attach canonical `Article URL:` lines under `## ` headings for long articles.

    Used at upload time so every chunk of a long article carries its exact source URL
    without cluttering the canonical on-disk Markdown.
    """
    url = article_url.strip()
    if not url or len(markdown.split()) <= min_words:
        return markdown

    citation_line = f"Article URL: {url}"
    result: list[str] = []
    in_code_fence = False

    for line in markdown.split("\n"):
        if line.strip().startswith("```"):
            in_code_fence = not in_code_fence
        result.append(line)
        if not in_code_fence and line.startswith("## "):
            result.append(citation_line)

    return "\n".join(result)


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
