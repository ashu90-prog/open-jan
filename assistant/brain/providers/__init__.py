"""Provider registry. Import is lazy per provider so an unused vendor costs nothing."""

from __future__ import annotations

from .base import Capability, Chunk, Message, Provider, ProviderError, ToolCall

REGISTRY: dict[str, str] = {
    "openai": "openai_compat:OpenAICompat",
    "openrouter": "openai_compat:OpenRouter",
    "groq": "openai_compat:Groq",
    "deepseek": "openai_compat:DeepSeek",
    "ollama": "openai_compat:Ollama",
    "custom": "openai_compat:Custom",
    "anthropic": "anthropic_p:Anthropic",
    "gemini": "gemini:Gemini",
    # Keyless: drive an already-signed-in agent CLI as a text model.
    "opencode-cli": "cli_agent:OpencodeCLI",
    "claude-cli": "cli_agent:ClaudeCLI",
    "codex-cli": "cli_agent:CodexCLI",
}


def build(provider: str, model: str, **opts) -> Provider:
    key = (provider or "").strip().lower()
    from .catalog import FREE
    if key in FREE:
        from .openai_compat import FreeProvider
        return FreeProvider(model=model, free=key, **opts)
    if key not in REGISTRY:
        raise ProviderError(f"unknown provider {provider!r}; known: {', '.join(sorted(REGISTRY))}",
                            retryable=False)
    mod_name, cls_name = REGISTRY[key].split(":")
    import importlib
    mod = importlib.import_module(f".{mod_name}", __package__)
    return getattr(mod, cls_name)(model=model, **opts)


__all__ = ["Capability", "Chunk", "Message", "Provider", "ProviderError", "ToolCall",
           "REGISTRY", "build"]
