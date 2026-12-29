"""Vector Store API uploader interface and Gemini File Search implementation."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
import logging
import math
from pathlib import Path
import re
import tempfile
import time
from typing import Dict, List, Optional, TypeVar

from src.cleaner import CleanedArticle, inject_section_citations
from src.config import Settings
from src.delta import DeltaPlan, RemoteFileRecord

logger = logging.getLogger(__name__)

REMOTE_FILENAME_PATTERN = re.compile(
    r"^(\d+)__([0-9a-fA-F]{12})(?:__.+)?\.md$"
)
DEFAULT_STORE_DISPLAY_NAME = "vq-prism-rag-store"
POLL_INTERVAL_SECONDS = 2.0
MAX_POLL_SECONDS = 180.0
DEFAULT_MAX_RETRIES = 4
RETRY_BASE_DELAY_SECONDS = 2.0
TRANSIENT_ERROR_TOKENS = (
    "429",
    "500",
    "502",
    "503",
    "504",
    "resource_exhausted",
    "unavailable",
    "deadline_exceeded",
    "rate limit",
    "timed out",
    "connection",
)

T = TypeVar("T")


@dataclass
class SyncStats:
    added: int = 0
    updated: int = 0
    skipped: int = 0
    chunks_embedded: int = 0
    pruned_duplicates: int = 0

    @property
    def files_embedded(self) -> int:
        return self.added + self.updated


def build_remote_filename(article: CleanedArticle, content_hash: str) -> str:
    """Build deterministic remote display name embedding article_id and hash."""
    return f"{article.article_id}__{content_hash}__{article.slug}.md"


def parse_remote_filename(display_name: str) -> Optional[tuple[int, str]]:
    """Extract (article_id, content_hash) from a remote document display name."""
    match = REMOTE_FILENAME_PATTERN.match(display_name.strip())
    if not match:
        return None
    return int(match.group(1)), match.group(2).lower()


def estimate_chunk_count(
    text: str, max_tokens: int = 512, overlap_tokens: int = 128
) -> int:
    """Estimate number of chunks produced for a text given token chunking params."""
    if not text.strip():
        return 0
    approx_tokens = max(1, math.ceil(len(text) / 4))
    if approx_tokens <= max_tokens:
        return 1
    step = max(1, max_tokens - overlap_tokens)
    return 1 + math.ceil((approx_tokens - max_tokens) / step)


def _is_transient_error(exc: BaseException) -> bool:
    """Return True if an exception indicates a retryable transient API/network error."""
    if isinstance(exc, (ConnectionError, TimeoutError)):
        return True
    lowered = str(exc).lower()
    return any(token in lowered for token in TRANSIENT_ERROR_TOKENS)


class VectorStoreUploader(ABC):
    """Abstract uploader for syncing Markdown documents to an AI Vector Store."""

    @abstractmethod
    def list_remote_files(self) -> Dict[int, RemoteFileRecord]:
        """Return currently indexed files keyed by article_id."""

    @abstractmethod
    def upload_article(self, article: CleanedArticle, content_hash: str) -> int:
        """Upload one Markdown document and return the number of embedded chunks."""

    @abstractmethod
    def delete_remote_file(self, remote_file_id: str) -> None:
        """Remove an outdated file from the Vector Store."""

    def prune_duplicates(self) -> int:
        """Remove any stale duplicate remote entries discovered during listing."""
        return 0

    def apply_delta(self, plan: DeltaPlan) -> SyncStats:
        """Apply a computed DeltaPlan with atomic upload-before-delete on updates."""
        stats = SyncStats(
            skipped=len(plan.skipped),
            pruned_duplicates=self.prune_duplicates(),
        )

        for article, content_hash in plan.added:
            chunks = self.upload_article(article, content_hash)
            stats.chunks_embedded += chunks
            stats.added += 1
            logger.info(
                "[ADDED] article_id=%d slug=%s (%d chunks)",
                article.article_id,
                article.slug,
                chunks,
            )

        for article, content_hash, old_record in plan.updated:
            # Upload new version BEFORE deleting old record so a transient failure
            # never leaves the knowledge base missing this article.
            chunks = self.upload_article(article, content_hash)
            self.delete_remote_file(old_record.remote_file_id)
            stats.chunks_embedded += chunks
            stats.updated += 1
            logger.info(
                "[UPDATED] article_id=%d slug=%s (%d chunks)",
                article.article_id,
                article.slug,
                chunks,
            )

        return stats


class GeminiFileSearchUploader(VectorStoreUploader):
    """Uploader backed by Google Gemini File Search Stores API."""

    def __init__(
        self,
        api_key: str,
        store_name: str = "",
        max_chunk_tokens: int = 512,
        chunk_overlap_tokens: int = 128,
        max_retries: int = DEFAULT_MAX_RETRIES,
        retry_base_delay: float = RETRY_BASE_DELAY_SECONDS,
    ) -> None:
        from google import genai
        from google.genai import types

        if not api_key:
            raise ValueError("API_KEY is required for GeminiFileSearchUploader.")

        self._types = types
        self.client = genai.Client(api_key=api_key)
        self.max_chunk_tokens = max_chunk_tokens
        self.chunk_overlap_tokens = chunk_overlap_tokens
        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay
        self._duplicate_remote_ids: List[str] = []
        self.store_name = self._resolve_or_create_store(store_name)
        logger.info("Connected to Gemini File Search Store: %s", self.store_name)

    def _call_with_retry(self, label: str, fn: Callable[[], T]) -> T:
        """Invoke a Gemini API call with exponential backoff on transient failures."""
        attempt = 0
        while True:
            try:
                return fn()
            except Exception as exc:
                if attempt >= self.max_retries or not _is_transient_error(exc):
                    raise
                delay = self.retry_base_delay * (2**attempt)
                attempt += 1
                logger.warning(
                    "Transient error during %s (%s); retrying %d/%d in %.1fs",
                    label,
                    exc,
                    attempt,
                    self.max_retries,
                    delay,
                )
                time.sleep(delay)

    def _resolve_or_create_store(self, store_name: str) -> str:
        """Use the provided store ID, reuse an existing default store, or create one."""
        if store_name:
            return store_name

        existing_stores = self._call_with_retry(
            "list_stores",
            lambda: list(self.client.file_search_stores.list()),
        )
        for existing in existing_stores:
            if existing.display_name == DEFAULT_STORE_DISPLAY_NAME and existing.name:
                logger.info(
                    "Reusing existing File Search Store '%s': %s",
                    DEFAULT_STORE_DISPLAY_NAME,
                    existing.name,
                )
                return existing.name

        created = self._call_with_retry(
            "create_store",
            lambda: self.client.file_search_stores.create(
                config={"display_name": DEFAULT_STORE_DISPLAY_NAME}
            ),
        )
        if not created.name:
            raise RuntimeError("Failed to create Gemini File Search Store.")
        logger.info("Created new File Search Store: %s", created.name)
        return created.name

    def list_remote_files(self) -> Dict[int, RemoteFileRecord]:
        """List all indexed documents in the File Search Store keyed by article_id."""
        remote_index: Dict[int, RemoteFileRecord] = {}
        self._duplicate_remote_ids = []

        docs = self._call_with_retry(
            "list_documents",
            lambda: list(
                self.client.file_search_stores.documents.list(parent=self.store_name)
            ),
        )
        for doc in docs:
            display_name = doc.display_name or ""
            parsed = parse_remote_filename(display_name)
            if parsed is None or not doc.name:
                continue
            article_id, content_hash = parsed
            if article_id in remote_index:
                self._duplicate_remote_ids.append(doc.name)
                continue
            remote_index[article_id] = RemoteFileRecord(
                article_id=article_id,
                remote_file_id=doc.name,
                content_hash=content_hash,
            )

        logger.info(
            "Indexed %d tracked remote documents in %s (%d duplicates detected)",
            len(remote_index),
            self.store_name,
            len(self._duplicate_remote_ids),
        )
        return remote_index

    def prune_duplicates(self) -> int:
        """Delete stale duplicate remote documents left over from interrupted runs."""
        pruned = 0
        for dup_id in self._duplicate_remote_ids:
            logger.info("[PRUNE] Removing duplicate remote document %s", dup_id)
            self.delete_remote_file(dup_id)
            pruned += 1
        self._duplicate_remote_ids = []
        return pruned

    def upload_article(self, article: CleanedArticle, content_hash: str) -> int:
        """Upload one cleaned Markdown document via the Gemini File Search API."""
        display_name = build_remote_filename(article, content_hash)
        enriched_md = inject_section_citations(article.markdown, article.html_url)
        chunking_config = self._types.ChunkingConfig(
            white_space_config=self._types.WhiteSpaceConfig(
                max_tokens_per_chunk=self.max_chunk_tokens,
                max_overlap_tokens=self.chunk_overlap_tokens,
            )
        )
        custom_metadata = [
            self._types.CustomMetadata(
                key="article_id", string_value=str(article.article_id)
            ),
            self._types.CustomMetadata(
                key="article_url", string_value=article.html_url
            ),
            self._types.CustomMetadata(
                key="content_hash", string_value=content_hash
            ),
        ]

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir) / display_name
            tmp_path.write_text(enriched_md, encoding="utf-8")

            operation = self._call_with_retry(
                f"upload:{display_name}",
                lambda: self.client.file_search_stores.upload_to_file_search_store(
                    file=str(tmp_path),
                    file_search_store_name=self.store_name,
                    config=self._types.UploadToFileSearchStoreConfig(
                        display_name=display_name,
                        mime_type="text/markdown",
                        chunking_config=chunking_config,
                        custom_metadata=custom_metadata,
                    ),
                ),
            )

            deadline = time.monotonic() + MAX_POLL_SECONDS
            while not operation.done:
                if time.monotonic() > deadline:
                    raise TimeoutError(
                        f"Timed out waiting for upload operation of {display_name}"
                    )
                time.sleep(POLL_INTERVAL_SECONDS)
                operation = self._call_with_retry(
                    f"poll:{display_name}",
                    lambda: self.client.operations.get(operation),
                )

            if operation.error:
                raise RuntimeError(
                    f"Upload failed for {display_name}: {operation.error}"
                )

        return estimate_chunk_count(
            enriched_md,
            max_tokens=self.max_chunk_tokens,
            overlap_tokens=self.chunk_overlap_tokens,
        )

    def delete_remote_file(self, remote_file_id: str) -> None:
        """Delete an outdated document from the Gemini File Search Store."""
        self._call_with_retry(
            f"delete:{remote_file_id}",
            lambda: self.client.file_search_stores.documents.delete(
                name=remote_file_id,
                config=self._types.DeleteDocumentConfig(force=True),
            ),
        )
        logger.info("[DELETED] remote_file_id=%s", remote_file_id)


def create_uploader(settings: Settings) -> VectorStoreUploader:
    """Instantiate the configured VectorStoreUploader."""
    if settings.ai_provider == "gemini":
        return GeminiFileSearchUploader(
            api_key=settings.api_key,
            store_name=settings.vector_store_id,
            max_chunk_tokens=settings.max_chunk_tokens,
            chunk_overlap_tokens=settings.chunk_overlap_tokens,
        )
    raise ValueError(
        f"Unsupported AI_PROVIDER='{settings.ai_provider}'. Supported: 'gemini'."
    )
