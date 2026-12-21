from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
RESUME_DIR = DATA_DIR / "resumes"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    dev_mode: bool = True
    frontend_url: str = "http://localhost:3000"
    database_url: str = f"sqlite:///{(DATA_DIR / 'bearcat.db').as_posix()}"

    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.6-flash"
    gemini_fallback_model: str = "gemini-3.5-flash-lite"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-haiku-5-5"

    serpapi_key: str = ""
    tavily_api_key: str = ""
    github_token: str = ""
    apollo_api_key: str = ""

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_id: str = ""

    def resolved_database_url(self) -> str:
        url = self.database_url
        # Make relative sqlite paths relative to backend/, not the CWD.
        if url.startswith("sqlite:///./"):
            url = f"sqlite:///{(BACKEND_DIR / url[len('sqlite:///./'):]).as_posix()}"
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()


for d in (DATA_DIR, UPLOAD_DIR, RESUME_DIR):
    d.mkdir(parents=True, exist_ok=True)
