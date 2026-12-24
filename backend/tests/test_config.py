from __future__ import annotations

from pathlib import Path

import pytest

from codejudge.core.config import Settings


def test_database_url_accepts_postgres_url_alias() -> None:
    database_url = "postgresql+psycopg://user:password@database:5432/codejudge"
    settings = Settings(_env_file=None, POSTGRES_URL=database_url)

    assert settings.DATABASE_URL == database_url


def test_batch_and_worker_settings_have_safe_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.BATCH_MAX_ITEMS == 500
    assert settings.BATCH_RATE_PER_HOUR == 20
    assert settings.MAX_ACTIVE_SUBMISSIONS_PER_USER == 1000
    assert settings.BATCH_REQUEST_MAX_BYTES == 20 * 1024 * 1024
    assert settings.BATCH_STALE_PENDING_SECONDS == 120
    assert settings.WORKER_CONCURRENCY >= 1
    assert settings.MAX_PARALLEL_CONTAINERS >= 1
    assert settings.AI_ENABLED is False
    assert settings.AI_OLLAMA_MODEL == "qwen2.5-coder:3b"
    assert settings.AI_TIMEOUT_SECONDS == 45
    assert settings.AI_RATE_LIMIT_PER_MINUTE == 10


def test_sandbox_workdir_defaults_to_user_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SANDBOX_WORKDIR", raising=False)

    settings = Settings(_env_file=None)

    assert settings.SANDBOX_WORKDIR == str(Path.home() / ".cache" / "codejudge")


@pytest.mark.parametrize(
    ("env", "secret", "is_safe"),
    [("dev", "change-me", True), ("prod", "change-me-" + "x" * 40, False), ("prod", "short", False), ("prod", "k" * 32, True)],
)
def test_production_requires_a_real_jwt_secret(env: str, secret: str, is_safe: bool) -> None:
    settings = Settings(_env_file=None, APP_ENV=env, JWT_SECRET=secret)

    assert (settings.insecure_production_settings() == []) is is_safe
