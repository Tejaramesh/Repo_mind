"""Settings and fixed product constants.

Constants come from the constitution, the PRD, and tasks.md T022. Secret values are read from
environment variables only and are never logged.
"""

from functools import lru_cache

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Pinned models (constitution: Technology and Operational Constraints; SC-028).
GEMMA_MODEL = (
    "gemma-4-26b-a4b-it"  # Google AI Studio; kept for app/llm/gemma.py, not wired by default
)
# The generation model for ask and impact: a chat model with tool calling, served through OpenRouter.
GENERATION_MODEL = "anthropic/claude-haiku-5.5"
GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"  # used only when EMBEDDING_PROVIDER=gemini
EMBEDDING_DIM = 1024
# Used when EMBEDDING_PROVIDER=openrouter. The workspace guardrail currently allows only this model
# (other embedding models return 404 from OpenRouter). It is asked for 1024 dimensions.
OPENROUTER_EMBEDDING_MODEL = "openai/text-embedding-3-small"
# Gemma on OpenRouter: the generation fallback when Google AI Studio is unavailable.
OPENROUTER_GENERATION_MODEL = GENERATION_MODEL
# The indexing and question-embedding model. The configured provider is OpenRouter.
EMBEDDING_MODEL = OPENROUTER_EMBEDDING_MODEL

# PRD 8.1 limits.
MAX_INDEXABLE_FILES = 2000
MAX_REPO_BYTES = 100 * 1024 * 1024
MAX_FILE_BYTES = 500 * 1024
MAX_REPOS_PER_USER = 5
QUESTIONS_PER_MINUTE = 20
TOP_K = 8
CHUNK_MAX_CHARS = 1500
CHUNK_OVERLAP_CHARS = 150

# Worker and session timing.
MAX_JOB_ATTEMPTS = 2
LEASE_SECONDS = 120
LEASE_RENEW_SECONDS = 30
SESSION_TTL_SECONDS = 8 * 3600
LOGIN_CODE_TTL_SECONDS = 60


class Settings(BaseSettings):
    """Environment-driven settings. Variable names are documented in README.md."""

    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    app_env: str = Field(default="development", alias="APP_ENV")

    database_url: str = Field(default="", alias="DATABASE_URL")
    database_owner_url: str = Field(default="", alias="DATABASE_OWNER_URL")

    github_app_client_id: str = Field(default="", alias="GITHUB_APP_CLIENT_ID")
    github_app_client_secret: str = Field(default="", alias="GITHUB_APP_CLIENT_SECRET")
    github_oauth_redirect_url: str = Field(
        default="",
        validation_alias=AliasChoices("GITHUB_OAUTH_REDIRECT_URL", "GITHUB_APP_CALLBACK_URL"),
    )

    session_signing_key: str = Field(
        default="", validation_alias=AliasChoices("SESSION_SIGNING_KEY", "SESSION_SECRET_KEY")
    )
    log_hash_key: str = Field(default="", alias="LOG_HASH_KEY")

    # "openrouter" (default; OPENROUTER_API_KEY, pay per token). "gemini" and "local" remain selectable.
    # Changing this requires re-indexing every repository.
    embedding_provider: str = Field(default="openrouter", alias="EMBEDDING_PROVIDER")
    openrouter_api_key: str = Field(default="", alias="OPENROUTER_API_KEY")
    google_api_key: str = Field(
        default="", validation_alias=AliasChoices("GOOGLE_API_KEY", "GEMINI_API_KEY")
    )

    frontend_origin: str = Field(default="http://localhost:5173", alias="FRONTEND_ORIGIN")
    frontend_preview_project: str = Field(default="", alias="FRONTEND_PREVIEW_PROJECT")

    retrieval_min_score: float | None = Field(default=None, alias="RETRIEVAL_MIN_SCORE")
    retrieval_high_score: float | None = Field(default=None, alias="RETRIEVAL_HIGH_SCORE")

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @model_validator(mode="after")
    def _check_thresholds(self) -> "Settings":
        # T022: production refuses to start without thresholds, and MIN must not exceed HIGH.
        if self.is_production:
            if self.retrieval_min_score is None or self.retrieval_high_score is None:
                raise ValueError(
                    "RETRIEVAL_MIN_SCORE and RETRIEVAL_HIGH_SCORE are required in production"
                )
        if (
            self.retrieval_min_score is not None
            and self.retrieval_high_score is not None
            and self.retrieval_min_score > self.retrieval_high_score
        ):
            raise ValueError("RETRIEVAL_MIN_SCORE must not exceed RETRIEVAL_HIGH_SCORE")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
