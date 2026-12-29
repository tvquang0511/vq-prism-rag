"""Unit tests for uploader utilities and delta application flow."""

from typing import Dict, List

from src.cleaner import CleanedArticle
from src.delta import DeltaPlan, RemoteFileRecord, compute_content_hash
from src.uploader import (
    VectorStoreUploader,
    build_remote_filename,
    estimate_chunk_count,
    parse_remote_filename,
)


class _FakeUploader(VectorStoreUploader):
    def __init__(self) -> None:
        self.uploaded: List[tuple[int, str]] = []
        self.deleted: List[str] = []

    def list_remote_files(self) -> Dict[int, RemoteFileRecord]:
        return {}

    def upload_article(self, article: CleanedArticle, content_hash: str) -> int:
        self.uploaded.append((article.article_id, content_hash))
        return 3

    def delete_remote_file(self, remote_file_id: str) -> None:
        self.deleted.append(remote_file_id)


def _make_article(article_id: int, markdown: str) -> CleanedArticle:
    return CleanedArticle(
        article_id=article_id,
        slug=f"article-{article_id}",
        title=f"Article {article_id}",
        html_url=f"https://support.optisigns.com/hc/en-us/articles/{article_id}",
        updated_at="2026-10-15T00:00:00Z",
        markdown=markdown,
    )


def test_build_and_parse_remote_filename() -> None:
    article = _make_article(12345, "# Title")
    content_hash = compute_content_hash(article.markdown)
    name = build_remote_filename(article, content_hash)
    assert name == f"12345__{content_hash}__article-12345.md"
    assert parse_remote_filename(name) == (12345, content_hash)
    assert parse_remote_filename(f"12345__{content_hash}.md") == (12345, content_hash)
    assert parse_remote_filename("unrelated.md") is None


def test_estimate_chunk_count() -> None:
    assert estimate_chunk_count("") == 0
    assert estimate_chunk_count("short text", max_tokens=512, overlap_tokens=128) == 1
    long_text = "a" * 4096  # ~1024 tokens
    assert estimate_chunk_count(long_text, max_tokens=512, overlap_tokens=128) == 3


def test_apply_delta_deletes_old_and_uploads_added_and_updated() -> None:
    a_added = _make_article(1, "new")
    a_updated = _make_article(2, "updated")
    a_skipped = _make_article(3, "same")

    plan = DeltaPlan(
        added=[(a_added, "aaaaaaaaaaaa")],
        updated=[
            (
                a_updated,
                "bbbbbbbbbbbb",
                RemoteFileRecord(2, "stores/s/documents/old-2", "111111111111"),
            )
        ],
        skipped=[a_skipped],
    )

    uploader = _FakeUploader()
    stats = uploader.apply_delta(plan)

    assert stats.added == 1
    assert stats.updated == 1
    assert stats.skipped == 1
    assert stats.files_embedded == 2
    assert stats.chunks_embedded == 6
    assert uploader.deleted == ["stores/s/documents/old-2"]
    assert uploader.uploaded == [(1, "aaaaaaaaaaaa"), (2, "bbbbbbbbbbbb")]
