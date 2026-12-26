from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str

    # Document storage configuration
    storage_dir: str = "storage"
    max_upload_size_mb: int = 10

    processing_job_timeout_seconds: int = 900
    processing_recovery_batch_size: int = 100

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
