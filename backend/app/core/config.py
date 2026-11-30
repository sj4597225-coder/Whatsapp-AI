from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "PulseWA"
    APP_ENV: str = "development"
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    LOG_LEVEL: str = "INFO"

    DATABASE_URL: str = "sqlite+aiosqlite:///./data/app.db"
    WA_ADAPTER: str = "wwebjs"  # "wwebjs" (Chromium full-chat bridge) or "neonize"
    WA_SESSION_DB: str = "./data/whatsapp_session.db"
    WA_DEVICE_NAME: str = "PulseWA Desktop"
    WWEBJS_BRIDGE_PORT: int = 8765
    WWEBJS_DATA_PATH: str = "./data/wwebjs_auth"
    WWEBJS_HEADLESS: bool = True
    MEDIA_DIR: str = "./data/media"

    APP_ACCESS_TOKEN: str = ""
    CORS_ORIGINS: str = "http://127.0.0.1:8000,http://localhost:8000"
    MAX_UPLOAD_SIZE_MB: int = 64

    # Groq AI Takeover
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-20b"

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def media_path(self) -> Path:
        path = Path(self.MEDIA_DIR)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def data_dir(self) -> Path:
        path = Path(self.WA_SESSION_DB).parent
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.data_dir
    settings.media_path
    return settings
