from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "SKYDIVING AI"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_PREFIX: str = "/api"

    # Security
    SECRET_KEY: str = "skydiving-ai-dev-secret-change-in-production-9f8e7d6c5b4a"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database
    DATABASE_URL: str = f"sqlite:///{BACKEND_ROOT / 'skydiving_ai.db'}"

    # Configurable AI Provider (Groq by default, OpenAI-compatible interface)
    AI_PROVIDER: str = "groq"
    AI_BASE_URL: str = "https://api.groq.com/openai/v1"
    AI_API_KEY: str = ""
    AI_MODEL: str = ""
    GROQ_API_KEY: str = ""
    AI_TIMEOUT_SECONDS: float = 45.0

    # Optional external integrations (server-side only, never exposed to frontend)
    GITHUB_TOKEN: str = ""
    GMAIL_CLIENT_ID: str = ""
    GMAIL_CLIENT_SECRET: str = ""
    GMAIL_REFRESH_TOKEN: str = ""
    GMAIL_USER: str = ""
    GOOGLE_CALENDAR_CREDENTIALS_PATH: str = ""
    POSTGRES_MCP_URL: str = ""
    SEARCH_API_KEY: str = ""
    SEARCH_PROVIDER: str = "duckduckgo"

    # Sandbox & safety
    SANDBOX_DIR: str = str(PROJECT_ROOT / "data" / "sandbox")
    MAX_UPLOAD_MB: int = 10
    RATE_LIMIT_PER_MINUTE: int = 120
    CODE_EXEC_TIMEOUT_SECONDS: int = 5

    # Local dev seed
    SEED_DEFAULT_USER: bool = True
    DEFAULT_USER_EMAIL: str = "pilot@skydiving.ai"
    DEFAULT_USER_PASSWORD: str = "SkydivingOS!2026"
    DEFAULT_USER_NAME: str = "Commander"

    @property
    def effective_ai_api_key(self) -> str:
        return (self.AI_API_KEY or self.GROQ_API_KEY or "").strip()

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def sandbox_path(self) -> Path:
        p = Path(self.SANDBOX_DIR).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache()
def get_settings() -> Settings:
    return Settings()
