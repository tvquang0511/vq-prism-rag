"""CLI entrypoint for the vq-prism-rag daily sync job."""

import argparse
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sys
from typing import Optional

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


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    """Parse optional CLI overrides while preserving zero-arg Docker execution."""
    parser = argparse.ArgumentParser(
        description="Scrape Help Center articles, normalize to Markdown, and delta-sync to Vector Store."
    )
    parser.add_argument(
        "--scrape-only",
        action="store_true",
        help="Scrape and normalize Markdown without uploading to the Vector Store.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Override ARTICLES_LIMIT environment variable.",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Optional directory to save cleaned <slug>.md files locally.",
    )
    parser.add_argument(
        "--summary-file",
        type=str,
        default=None,
        help="Optional path to write a JSON run summary artifact.",
    )
    return parser.parse_args(argv)


def run_pipeline(argv: Optional[list[str]] = None) -> int:
    """Run one-shot scrape -> clean -> delta -> upload cycle."""
    args = parse_args(argv)
    settings = load_settings()

    articles_limit = args.limit if args.limit is not None else settings.articles_limit
    output_dir = args.output_dir if args.output_dir is not None else settings.output_dir

    if not args.scrape_only and not settings.api_key:
        logger.error("Missing API_KEY environment variable.")
        return 1

    logger.info(
        "Starting vq-prism-rag pipeline (provider=%s, limit=%d, chunk=%d/%d)",
        settings.ai_provider,
        articles_limit,
        settings.max_chunk_tokens,
        settings.chunk_overlap_tokens,
    )

    raw_articles = fetch_articles(
        settings.zendesk_base_url,
        articles_limit,
        extra_search_queries=settings.extra_search_queries,
    )
    if not raw_articles:
        logger.error("No published articles fetched from %s", settings.zendesk_base_url)
        return 1

    cleaned_articles = [
        build_markdown_document(article, settings.zendesk_base_url)
        for article in raw_articles
    ]
    logger.info("Normalized %d articles to clean Markdown", len(cleaned_articles))

    if output_dir:
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)
        for doc in cleaned_articles:
            (out_path / f"{doc.slug}.md").write_text(doc.markdown, encoding="utf-8")
        logger.info("Saved %d Markdown files to %s", len(cleaned_articles), out_path)

    if args.scrape_only:
        logger.info("Scrape-only mode enabled; skipping Vector Store upload.")
        return 0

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
        "[SUMMARY] added=%d, updated=%d, skipped=%d, pruned=%d | total_files_embedded=%d | total_chunks=%d",
        stats.added,
        stats.updated,
        stats.skipped,
        stats.pruned_duplicates,
        stats.files_embedded,
        stats.chunks_embedded,
    )

    if args.summary_file:
        summary_path = Path(args.summary_file)
        summary_path.parent.mkdir(parents=True, exist_ok=True)
        summary_payload = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "provider": settings.ai_provider,
            "articles_scraped": len(cleaned_articles),
            "added": stats.added,
            "updated": stats.updated,
            "skipped": stats.skipped,
            "pruned_duplicates": stats.pruned_duplicates,
            "total_files_embedded": stats.files_embedded,
            "total_chunks": stats.chunks_embedded,
        }
        summary_path.write_text(
            json.dumps(summary_payload, indent=2), encoding="utf-8"
        )
        logger.info("Wrote run summary artifact to %s", summary_path)

    return 0


if __name__ == "__main__":
    sys.exit(run_pipeline())
