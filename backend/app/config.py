from __future__ import annotations

import secrets
from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_ENV: str = "development"
    APP_NAME: str = "STACK MARKET API"

    DATABASE_URL: str = "sqlite:///./stack_market.db"
    DEMO_DATABASE_URL: str = "sqlite:///./stack_market_demo.db"

    JWT_SECRET: str = secrets.token_urlsafe(48)
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 720

    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "StackMarket@Admin2026"
    ADMIN_EMAIL: str = "admin@stackmarket.local"

    # Optional group-locked moderator passwords (must be explicitly configured to seed moderators)
    MODERATOR_PASSWORD_A: str | None = None
    MODERATOR_PASSWORD_B: str | None = None
    MODERATOR_PASSWORD_C: str | None = None
    MODERATOR_PASSWORD_D: str | None = None

    DEFAULT_STARTING_BUDGET: int = 500
    DEFAULT_BID_INCREMENT: int = 10
    DEFAULT_AUCTION_DURATION_SECONDS: int = 60
    DEFAULT_EXTENSION_SECONDS: int = 15
    DEFAULT_ANTI_SNIPE_ENABLED: bool = True
    DEFAULT_ANTI_SNIPE_WINDOW_SECONDS: int = 10
    DEFAULT_ANTI_SNIPE_EXTEND_SECONDS: int = 10

    BCRYPT_ROUNDS: int = 10
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    ENABLE_BACKGROUND_TIMER: bool = True

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


# Stable secret fallback for local dev restarts (avoid rotating tokens on uvicorn reload)
def get_jwt_secret() -> str:
    return get_settings().JWT_SECRET
