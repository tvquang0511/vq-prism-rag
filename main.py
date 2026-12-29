"""CLI entrypoint for the vq-prism-rag daily sync job."""

import logging
import sys

from src.config import load_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def run_pipeline() -> int:
    """Run one-shot scrape -> clean -> delta -> upload cycle."""
    settings = load_settings()
    logger.info(
        "Starting vq-prism-rag pipeline (provider=%s, limit=%d)",
        settings.ai_provider,
        settings.articles_limit,
    )

    # TODO: Wire together:
    # 1. raw_articles = fetch_articles(settings.zendesk_base_url, settings.articles_limit)
    # 2. cleaned = [build_markdown_document(a, settings.zendesk_base_url) for a in raw_articles]
    # 3. remote_index = uploader.list_remote_files()
    # 4. plan = build_delta_plan(cleaned, remote_index)
    # 5. stats = uploader.apply_delta(plan)
    # 6. logger.info("[SUMMARY] added=%d, updated=%d, skipped=%d, chunks=%d", ...)

    logger.info("Skeleton pipeline initialized successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(run_pipeline())
