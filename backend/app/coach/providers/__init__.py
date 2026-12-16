"""Language models the coach can use. The LLM_PROVIDER setting picks one."""

from app.coach.providers.base import Provider
from app.coach.providers.ollama import OllamaProvider
from app.config import Settings


def create_provider(settings: Settings) -> Provider:
    if settings.llm_provider == "ollama":
        return OllamaProvider(settings.ollama_url, settings.ollama_model)

    # The API vendors' SDKs take seconds to load, so a local setup skips them.
    from app.coach.providers.api import AnthropicProvider, GeminiProvider, OpenAIProvider

    if settings.api_vendor == "openai":
        return OpenAIProvider(settings.openai_api_key, settings.api_model)
    if settings.api_vendor == "gemini":
        return GeminiProvider(settings.gemini_api_key, settings.api_model)
    return AnthropicProvider(settings.anthropic_api_key, settings.api_model)
