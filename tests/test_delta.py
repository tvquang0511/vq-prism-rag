"""Unit tests for delta detection logic."""

from src.cleaner import CleanedArticle
from src.delta import RemoteFileRecord, build_delta_plan, compute_content_hash


def _make_article(article_id: int, markdown: str) -> CleanedArticle:
    return CleanedArticle(
        article_id=article_id,
        slug=f"article-{article_id}",
        title=f"Article {article_id}",
        html_url=f"https://support.optisigns.com/hc/en-us/articles/{article_id}",
        updated_at="2026-10-15T00:00:00Z",
        markdown=markdown,
    )


def test_build_delta_plan_classifies_added_updated_skipped() -> None:
    a1 = _make_article(1, "same content")
    a2 = _make_article(2, "new updated content")
    a3 = _make_article(3, "brand new article")

    remote_index = {
        1: RemoteFileRecord(1, "file_1", compute_content_hash("same content")),
        2: RemoteFileRecord(2, "file_2", compute_content_hash("old content")),
    }

    plan = build_delta_plan([a1, a2, a3], remote_index)

    assert len(plan.skipped) == 1
    assert plan.skipped[0].article_id == 1
    assert len(plan.updated) == 1
    assert plan.updated[0][0].article_id == 2
    assert len(plan.added) == 1
    assert plan.added[0][0].article_id == 3
