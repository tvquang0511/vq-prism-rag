"""Delta detection utilities for incremental Vector Store sync."""

from dataclasses import dataclass, field
import hashlib
from typing import Dict, List, Tuple

from src.cleaner import CleanedArticle


@dataclass(frozen=True)
class RemoteFileRecord:
    article_id: int
    remote_file_id: str
    content_hash: str


@dataclass
class DeltaPlan:
    added: List[Tuple[CleanedArticle, str]] = field(default_factory=list)
    updated: List[Tuple[CleanedArticle, str, RemoteFileRecord]] = field(default_factory=list)
    skipped: List[CleanedArticle] = field(default_factory=list)


def compute_content_hash(content: str) -> str:
    """Return a short deterministic SHA-256 hash of normalized Markdown."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]


def build_delta_plan(
    articles: List[CleanedArticle],
    remote_index: Dict[int, RemoteFileRecord],
) -> DeltaPlan:
    """Classify scraped articles into added, updated, and skipped."""
    plan = DeltaPlan()
    for article in articles:
        local_hash = compute_content_hash(article.markdown)
        existing = remote_index.get(article.article_id)
        if existing is None:
            plan.added.append((article, local_hash))
        elif existing.content_hash != local_hash:
            plan.updated.append((article, local_hash, existing))
        else:
            plan.skipped.append(article)
    return plan
