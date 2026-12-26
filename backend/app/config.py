from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Reads from environment variables, then from backend/.env
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str

    # multilingual-e5-small outputs 384-dim vectors (base: 768, large: 1024).
    # The vector column below is created with this size, so changing the
    # embedding model later means recreating the chunks table.
    embedding_model: str = "intfloat/multilingual-e5-small"
    embedding_dim: int = 384

    # Vercel refuses request bodies over 4.5 MB
    max_upload_bytes: int = 4 * 1024 * 1024

    gemini_api_key: str | None = None
    gemini_model: str | None = None

    openrouter_api_key: SecretStr | None = None
    openrouter_model: str | None = None

    # Required by every HTTP route except /health
    api_key: SecretStr | None = None


settings = Settings()
