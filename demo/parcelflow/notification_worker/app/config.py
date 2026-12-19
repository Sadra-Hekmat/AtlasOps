from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "parcelflow-notification-worker"
    rabbitmq_url: str = "amqp://atlasops:atlasops-local@localhost:5672/"
    # When set, the worker also calls the Orders API. That call is deliberately not
    # in the declared architecture, so AtlasOps should flag it (make demo-drift).
    order_lookup_url: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
