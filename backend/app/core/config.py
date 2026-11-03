from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DB = BACKEND_DIR / "data" / "scia.db"
DEFAULT_RUNTIME = BACKEND_DIR / "runtime"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = f"sqlite:///{DEFAULT_DB}"
    runtime_dir: str = str(DEFAULT_RUNTIME)

    @field_validator("database_url", "runtime_dir", mode="before")
    @classmethod
    def blank_to_default(cls, value: str | None, info):
        if value is None or str(value).strip() == "":
            if info.field_name == "database_url":
                return f"sqlite:///{DEFAULT_DB}"
            return str(DEFAULT_RUNTIME)
        return value
    ai_provider: str = "mock"
    dify_base_url: str = ""
    dify_api_key: str = ""
    mock_rpa: bool = True
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def runtime_path(self) -> Path:
        return Path(self.runtime_dir)

    @property
    def dify_configured(self) -> bool:
        return bool(self.dify_base_url and self.dify_api_key)


settings = Settings()
