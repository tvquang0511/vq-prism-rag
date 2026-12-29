"""CLI entrypoint for the vq-prism-rag daily sync job."""

import logging
from pathlib import Path
import sys

from src.cleaner import build_markdown_document
from src.config import load_settings
from src.delta import build_delta_plan
from src.scraper import fetch_articles
from src.uploader import create_uploader

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def run_pipeline() -> int:
    """Run one-shot scrape -> clean -> delta -> upload cycle."""
    settings = load_settings()
    if not settings.api_key:
        logger.error("Missing API_KEY environment variable.")
        return 1

    logger.info(
        "Starting vq-prism-rag pipeline (provider=%s, limit=%d, chunk=%d/%d)",
        settings.ai_provider,
        settings.articles_limit,
        settings.max_chunk_tokens,
        settings.chunk_overlap_tokens,
    )

    raw_articles = fetch_articles(settings.zendesk_base_url, settings.articles_limit)
    if not raw_articles:
        logger.error("No published articles fetched from %s", settings.zendesk_base_url)
        return 1

    cleaned_articles = [
        build_markdown_document(article, settings.zendesk_base_url)
        for article in raw_articles
    ]
    logger.info("Normalized %d articles to clean Markdown", len(cleaned_articles))

    if settings.output_dir:
        out_path = Path(settings.output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        for doc in cleaned_articles:
            (out_path / f"{doc.slug}.md").write_text(doc.markdown, encoding="utf-8")
        logger.info("Saved %d Markdown files to %s", len(cleaned_articles), out_path)

    uploader = create_uploader(settings)
    remote_index = uploader.list_remote_files()
    plan = build_delta_plan(cleaned_articles, remote_index)
    logger.info(
        "Delta check complete: added=%d, updated=%d, skipped=%d",
        len(plan.added),
        len(plan.updated),
        len(plan.skipped),
    )

    stats = uploader.apply_delta(plan)
    logger.info(
        "[SUMMARY] added=%d, updated=%d, skipped=%d | total_files_embedded=%d | total_chunks=%d",
        stats.added,
        stats.updated,
        stats.skipped,
        stats.files_embedded,
        stats.chunks_embedded,
    )
    return 0


if __name__ == "__main__":
    sys.exit(run_pipeline())
