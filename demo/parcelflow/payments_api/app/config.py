from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "parcelflow-payments-api"
    payment_failure_rate: float = Field(default=0.10, ge=0, le=1)
    payment_min_latency_ms: int = Field(default=60, ge=0, le=10_000)
    payment_max_latency_ms: int = Field(default=260, ge=0, le=10_000)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if settings.payment_max_latency_ms < settings.payment_min_latency_ms:
        raise ValueError("PAYMENT_MAX_LATENCY_MS must be greater than PAYMENT_MIN_LATENCY_MS")
    return settings
