from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg2://atlas:atlas_dev_password@localhost:5432/atlas"
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    gemini_api_key: str | None = None
    google_api_key: str | None = None
    llm_model: str = "gpt-4o"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = 1536
    anthropic_api_key: str | None = None
    anthropic_base_url: str | None = None
    use_mock_providers: bool = False
    qdrant_url: str = "http://localhost:6333"
    atlas_clone_root: str = "/tmp/atlas_clones"
    atlas_cors_origins: str = "http://localhost:5173"
    atlas_api_keys: str | None = None
    use_celery: bool = False
    redis_url: str = "redis://localhost:6379/0"

    @property
    def effective_gemini_key(self) -> str | None:
        return self.gemini_api_key or self.google_api_key

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.atlas_cors_origins.split(",") if origin.strip()]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
