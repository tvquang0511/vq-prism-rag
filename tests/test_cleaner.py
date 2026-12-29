"""Unit tests for HTML-to-Markdown normalization and RAG enrichment."""

from src.cleaner import (
    build_markdown_document,
    clean_html_to_markdown,
    inject_section_citations,
    slugify,
)
from src.scraper import RawArticle


def test_slugify_normalizes_title() -> None:
    assert slugify("How to Add a YouTube Video?") == "how-to-add-a-youtube-video"
    assert slugify("   ") == "untitled"


def test_clean_html_strips_unwanted_tags_and_ads() -> None:
    html = """
    <nav><a href="/home">Home</a></nav>
    <div class="ad-banner">Buy now!</div>
    <script>alert('xss')</script>
    <style>.foo { color: red; }</style>
    <h2>Step 1: Open App</h2>
    <p>Click <strong>YouTube</strong> to continue.</p>
    <footer>Copyright 2026</footer>
    """
    md = clean_html_to_markdown(html, "https://support.optisigns.com")
    assert "## Step 1: Open App" in md
    assert "**YouTube**" in md
    assert "Buy now!" not in md
    assert "alert(" not in md
    assert "color: red" not in md
    assert "Copyright 2026" not in md
    assert "Home" not in md


def test_clean_html_resolves_relative_links_and_preserves_code_blocks() -> None:
    html = """
    <h3>API Example</h3>
    <p>See <a href="/hc/en-us/articles/123">related guide</a> or
    <a href="mailto:support@optisigns.com">email us</a>.</p>
    <pre><code class="language-bash">curl -X GET https://api.optisigns.com/v1/screens</code></pre>
    """
    md = clean_html_to_markdown(html, "https://support.optisigns.com")
    assert "### API Example" in md
    assert "(https://support.optisigns.com/hc/en-us/articles/123)" in md
    assert "(mailto:support@optisigns.com)" in md
    assert "```bash" in md
    assert "curl -X GET https://api.optisigns.com/v1/screens" in md


def test_clean_html_strips_toc_related_and_normalizes_callout_tables() -> None:
    html = """
    <ul>
      <li><a href="#step-1">Step 1</a></li>
      <li><a href="#step-2">Step 2</a></li>
    </ul>
    <h2>Step 1</h2>
    <table><tr><td><strong>NOTE:</strong> Use a public URL.</td></tr></table>
    <table>
      <tr><th>Plan</th><th>Screens</th></tr>
      <tr><td>Standard</td><td>10</td></tr>
    </table>
    <hr/>
    <h3>Related Articles</h3>
    <ul><li><a href="/hc/en-us/articles/999">Unrelated Link</a></li></ul>
    """
    md = clean_html_to_markdown(html, "https://support.optisigns.com")
    assert "#step-1" not in md
    assert "> **NOTE:** Use a public URL." in md
    assert "| Plan | Screens |" in md
    assert "Related Articles" not in md
    assert "Unrelated Link" not in md


def test_inject_section_citations_only_for_long_docs_and_skips_code_fences() -> None:
    url = "https://support.optisigns.com/hc/en-us/articles/42"
    short_md = "# Short\n\n## Section\nHello world."
    assert inject_section_citations(short_md, url) == short_md

    filler = " ".join(["word"] * 360)
    long_md = (
        f"# Long Guide\n\n{filler}\n\n"
        "## Setup\nSteps here.\n\n"
        "```markdown\n## Fake Heading Inside Code\n```\n"
    )
    enriched = inject_section_citations(long_md, url)
    assert f"## Setup\nArticle URL: {url}" in enriched
    assert f"## Fake Heading Inside Code\nArticle URL: {url}" not in enriched


def test_build_markdown_document_embeds_metadata_header() -> None:
    raw = RawArticle(
        article_id=42,
        title="How to Add a YouTube Video",
        html_url="https://support.optisigns.com/hc/en-us/articles/42",
        updated_at="2026-10-15T10:00:00Z",
        body_html="<p>Paste the video URL.</p>",
    )
    doc = build_markdown_document(raw, "https://support.optisigns.com")
    assert doc.article_id == 42
    assert doc.slug == "how-to-add-a-youtube-video"
    assert doc.markdown.startswith("# How to Add a YouTube Video\n\n")
    assert "Article URL: https://support.optisigns.com/hc/en-us/articles/42" in doc.markdown
    assert "Last Updated: 2026-10-15T10:00:00Z" in doc.markdown
    assert "Paste the video URL." in doc.markdown
