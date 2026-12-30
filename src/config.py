"""Application configuration loaded from environment variables."""

from dataclasses import dataclass
import os

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    ai_provider: str
    api_key: str
    vector_store_id: str
    zendesk_base_url: str
    articles_limit: int
    extra_search_queries: tuple[str, ...] = ()
    max_chunk_tokens: int = 512
    chunk_overlap_tokens: int = 128
    output_dir: str = ""


def load_settings() -> Settings:
    """Load and return runtime settings from environment variables."""
    ai_provider = os.getenv("AI_PROVIDER", "gemini").strip().lower()
    api_key = (
        os.getenv("API_KEY")
        or os.getenv("GEMINI_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or ""
    ).strip()
    vector_store_id = (
        os.getenv("VECTOR_STORE_ID")
        or os.getenv("FILE_SEARCH_STORE_ID")
        or ""
    ).strip()
    raw_queries = os.getenv("EXTRA_SEARCH_QUERIES", "youtube")
    extra_queries = tuple(q.strip() for q in raw_queries.split(",") if q.strip())

    return Settings(
        ai_provider=ai_provider,
        api_key=api_key,
        vector_store_id=vector_store_id,
        zendesk_base_url=os.getenv(
            "ZENDESK_BASE_URL", "https://support.optisigns.com"
        ).rstrip("/"),
        articles_limit=int(os.getenv("ARTICLES_LIMIT", "40")),
        extra_search_queries=extra_queries,
        max_chunk_tokens=int(os.getenv("MAX_CHUNK_TOKENS", "512")),
        chunk_overlap_tokens=int(os.getenv("CHUNK_OVERLAP_TOKENS", "128")),
        output_dir=os.getenv("OUTPUT_DIR", "").strip(),
    )
