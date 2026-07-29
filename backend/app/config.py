
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg2://atlas:atlas_dev_password@localhost:5432/atlas"
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    llm_model: str = "gpt-4o"
    embedding_model: str = "text-embedding-3-small"
    anthropic_api_key: str | None = None
    qdrant_url: str = "http://localhost:6333"
    atlas_clone_root: str = "/tmp/atlas_clones"
    atlas_cors_origins: str = "http://localhost:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.atlas_cors_origins.split(",") if origin.strip()]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
