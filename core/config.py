"""Application configuration from environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    bot_token: str

    postgres_user: str = "aicfo"
    postgres_password: str = "change_me"
    postgres_db: str = "aicfo"
    postgres_host: str = "db"
    postgres_port: int = 5432

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def database_url_sync(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    openrouter_api_key: str = ""
    deepseek_api_key: str = ""
    llm_model: str = "deepseek/deepseek-chat"

    api_host: str = "0.0.0.0"
    api_port: int = 8000

    cors_origins: list[str] = ["*"]

    admin_ids: str = ""

    @property
    def admin_ids_list(self) -> list[int]:
        if not self.admin_ids:
            return []
        return [int(x.strip()) for x in self.admin_ids.split(",") if x.strip()]

    max_file_size_mb: int = 10
    ai_rate_limit_per_minute: int = 10

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


settings = Settings()
