import os

from pydantic_settings import BaseSettings, SettingsConfigDict

ENVIRONMENT = os.getenv("ATLAS_ENV", "dev")

ENV_FILES = {
    "dev": ".env",
    "test": ".env.test",
    "production": ".env.production",
}

if ENVIRONMENT not in ENV_FILES:
    raise ValueError(
        f"Unsupported ATLAS_ENV: {ENVIRONMENT}. Expected one of: {', '.join(ENV_FILES)}"
    )


class Settings(BaseSettings):
    database_url: str

    # Document storage configuration
    storage_dir: str = "storage"
    max_upload_size_mb: int = 10

    processing_job_timeout_seconds: int = 900
    processing_recovery_batch_size: int = 100

    # Retry configuration
    processing_max_attempts: int = 3
    processing_retry_base_delay_seconds: int = 30
    processing_retry_max_delay_seconds: int = 300
    processing_retry_batch_size: int = 100

    model_config = SettingsConfigDict(
        env_file=ENV_FILES[ENVIRONMENT],
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
