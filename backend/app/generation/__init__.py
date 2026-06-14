"""Generation layer: provider selection happens here, nowhere else."""
from ..config import get_settings
from .base import GenerationError, GenerationProvider
from .mock_provider import MockProvider


def get_provider() -> GenerationProvider:
    settings = get_settings()
    if settings.anthropic_api_key:
        # Imported lazily so the app runs even if the SDK isn't installed
        # in a mock-only environment.
        from .anthropic_provider import AnthropicProvider
        return AnthropicProvider(api_key=settings.anthropic_api_key,
                                 model=settings.generation_model)
    return MockProvider()


__all__ = ["get_provider", "GenerationProvider", "GenerationError"]
