from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "parcelflow-orders-api"
    database_url: str = "postgresql+asyncpg://atlasops:atlasops-local@localhost:5432/parcelflow"


@lru_cache
def get_settings() -> Settings:
    return Settings()
