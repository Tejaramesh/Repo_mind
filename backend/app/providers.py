"""Production provider wiring (T086). Embeddings use the free Gemini API.. Built from environment settings; never logs key values."""

from typing import TYPE_CHECKING

from app.config import get_settings
from app.github.visibility import HttpxVisibilityChecker
from app.ingestion.clone import GitCloner
from app.llm.gemini_embeddings import GeminiEmbeddings
from app.llm.openrouter_generation import OpenRouterGeneration

if TYPE_CHECKING:
    from app.main import Providers


def _embedding_for(settings):
    if settings.embedding_provider == "local":
        from app.llm.local_embeddings import LocalEmbeddings

        return LocalEmbeddings()
    if settings.embedding_provider == "openrouter":
        if not settings.openrouter_api_key:
            raise RuntimeError("Missing provider keys: OPENROUTER_API_KEY")
        from app.llm.openrouter_embeddings import OpenRouterEmbeddings

        return OpenRouterEmbeddings(settings.openrouter_api_key)
    if settings.embedding_provider != "gemini":
        raise RuntimeError("EMBEDDING_PROVIDER must be 'gemini', 'local', or 'openrouter'")
    return GeminiEmbeddings(settings.google_api_key)


def build_production_providers() -> "Providers":
    # Imported here, not at module level: app.main imports this module while it is loading.
    from app.main import Providers

    settings = get_settings()
    missing = [
        name for name, value in (("OPENROUTER_API_KEY", settings.openrouter_api_key),) if not value
    ]
    if missing:
        raise RuntimeError(f"Missing provider keys: {', '.join(missing)}")
    return Providers(
        embedding=_embedding_for(settings),
        generation=OpenRouterGeneration(settings.openrouter_api_key),
        visibility=HttpxVisibilityChecker(),
        cloner=GitCloner(),
    )
