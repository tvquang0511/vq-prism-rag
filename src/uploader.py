"""Vector Store API uploader interface and implementation skeleton."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Dict

from src.cleaner import CleanedArticle
from src.delta import DeltaPlan, RemoteFileRecord


@dataclass
class SyncStats:
    added: int = 0
    updated: int = 0
    skipped: int = 0
    chunks_embedded: int = 0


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

    def apply_delta(self, plan: DeltaPlan) -> SyncStats:
        """Apply a computed DeltaPlan (added/updated/skipped) and return stats."""
        stats = SyncStats(skipped=len(plan.skipped))

        for article, content_hash in plan.added:
            stats.chunks_embedded += self.upload_article(article, content_hash)
            stats.added += 1

        for article, content_hash, old_record in plan.updated:
            self.delete_remote_file(old_record.remote_file_id)
            stats.chunks_embedded += self.upload_article(article, content_hash)
            stats.updated += 1

        return stats
