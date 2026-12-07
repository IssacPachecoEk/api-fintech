from functools import lru_cache

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "API de ejecución de transacciones"
    app_version: str = "1.0.0"
    secret_token: SecretStr = Field(min_length=32, max_length=256)
    allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1", "testserver", "api")
    max_request_body_bytes: int = Field(default=16384, ge=1024, le=1048576)
    database_url: str = (
        "postgresql+psycopg://transactions:transactions@localhost:5432/transactions"
    )
    database_pool_size: int = Field(default=10, ge=1)
    database_max_overflow: int = Field(default=20, ge=0)
    redis_url: str = "redis://localhost:6379/0"
    cache_ttl_seconds: int = Field(default=7200, ge=1)
    provider_base_url: str = "http://localhost:3001"
    provider_timeout_seconds: float = Field(default=3.0, gt=0)

    @field_validator("secret_token")
    @classmethod
    def validate_secret_token(cls, token: SecretStr) -> SecretStr:
        raw_token = token.get_secret_value()
        try:
            raw_token.encode("ascii")
        except UnicodeEncodeError as exc:
            raise ValueError("SECRET_TOKEN debe contener únicamente caracteres ASCII.") from exc
        if any(character.isspace() for character in raw_token):
            raise ValueError("SECRET_TOKEN no puede contener espacios.")
        return token


@lru_cache
def get_settings() -> Settings:
    return Settings()
