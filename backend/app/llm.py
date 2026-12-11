from langchain_openrouter import ChatOpenRouter

from app.config import Settings


def build_chat_model(settings: Settings) -> ChatOpenRouter | None:
    """The agent's model, or None when OpenRouter is not configured."""
    if not (settings.openrouter_api_key and settings.openrouter_model):
        return None
    return ChatOpenRouter(
        model=settings.openrouter_model,
        api_key=settings.openrouter_api_key,
        temperature=0,
        timeout=60_000,  # milliseconds
        max_retries=1,
    )