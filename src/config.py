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


def load_settings() -> Settings:
    """Load and return runtime settings from environment variables."""
    return Settings(
        ai_provider=os.getenv("AI_PROVIDER", "openai").strip().lower(),
        api_key=os.getenv("API_KEY", "").strip(),
        vector_store_id=os.getenv("VECTOR_STORE_ID", "").strip(),
        zendesk_base_url=os.getenv(
            "ZENDESK_BASE_URL", "https://support.optisigns.com"
        ).rstrip("/"),
        articles_limit=int(os.getenv("ARTICLES_LIMIT", "40")),
    )
