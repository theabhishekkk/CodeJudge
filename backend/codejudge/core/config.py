from __future__ import annotations

import os
import socket
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "CodeJudge"
    APP_ENV: Literal["dev", "prod", "test"] = "dev"
    DATABASE_URL: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/codejudge",
        validation_alias=AliasChoices("DATABASE_URL", "POSTGRES_URL"),
    )
    REDIS_URL: str = "redis://localhost:6379/0"
    BROKER_URL: str = "amqp://guest:guest@localhost:5672//"
    JWT_SECRET: str = "change-me-in-production-please-use-long-enough-key"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    RATE_LIMIT_PER_MINUTE: int = 60
    LOGIN_RATE_LIMIT_PER_MINUTE: int = Field(default=10, ge=1)
    BATCH_MAX_ITEMS: int = 500
    BATCH_RATE_PER_HOUR: int = 20
    MAX_ACTIVE_SUBMISSIONS_PER_USER: int = 1000
    BATCH_REQUEST_MAX_BYTES: int = 20 * 1024 * 1024
    BATCH_STALE_PENDING_SECONDS: int = 120
    # Must exceed the 60-second worker lease, or live work would be graded twice.
    WORKER_LOST_SECONDS: int = Field(default=90, ge=70)
    SUBMISSION_MAX_ATTEMPTS: int = Field(default=3, ge=1, le=10)
    AI_ENABLED: bool = False
    AI_OLLAMA_URL: str = "http://ollama:11434"
    AI_OLLAMA_MODEL: str = "qwen2.5-coder:3b"
    AI_TIMEOUT_SECONDS: int = Field(default=45, ge=5, le=120)
    AI_RATE_LIMIT_PER_MINUTE: int = Field(default=10, ge=1, le=60)
    WORKER_CONCURRENCY: int = Field(default_factory=lambda: min(os.cpu_count() or 1, 4), ge=1)
    MAX_PARALLEL_CONTAINERS: int = Field(default_factory=lambda: (os.cpu_count() or 1) * 2, ge=1)
    WORKER_HOST_ID: str = Field(default_factory=socket.gethostname)
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    SANDBOX_WORKDIR: str = Field(
        default_factory=lambda: str(Path.home() / ".cache" / "codejudge")
    )
    SANDBOX_RUNTIME: str = ""
    SANDBOX_CPUS: float = Field(default=1.0, gt=0, le=16)
    COMPILE_MEMORY_MB: int = Field(default=512, ge=128)
    STOP_ON_FIRST_FAIL: bool = True
    # Repeat a timed-out test with no other sandbox running before reporting TLE.
    CONFIRM_TIMEOUTS: bool = True
    POSTGRES_DB: str = "codejudge"
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    API_PREFIX: str = "/api"
    FRONTEND_ORIGIN: str = "http://localhost:5173"
    CORS_ALLOW_ORIGINS: str = "http://localhost:5173"

    def insecure_production_settings(self) -> list[str]:
        """Name the settings that must be changed before the API may serve production traffic."""
        if self.APP_ENV != "prod":
            return []
        problems = []
        if self.JWT_SECRET.startswith("change-me") or len(self.JWT_SECRET) < 32:
            problems.append("JWT_SECRET must be a random value of at least 32 characters")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
