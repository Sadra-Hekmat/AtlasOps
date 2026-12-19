from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "parcelflow-gateway"
    orders_api_url: str = "http://localhost:8101"
    payments_api_url: str = "http://localhost:8102"
    rabbitmq_url: str = "amqp://atlasops:atlasops-local@localhost:5672/"


@lru_cache
def get_settings() -> Settings:
    return Settings()
