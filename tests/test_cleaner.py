"""Unit tests for HTML-to-Markdown normalization."""

from src.cleaner import slugify


def test_slugify_normalizes_title() -> None:
    assert slugify("How to Add a YouTube Video?") == "how-to-add-a-youtube-video"
    assert slugify("   ") == "untitled"
