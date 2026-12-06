from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str
    upload_dir: str = "uploads"
    max_img_mb: int = 5
    max_imgs: int = 999
    log_dir: str = "logs"
    user_phone: str

    @property
    def upload_path(self) -> Path:
        p = BASE_DIR / self.upload_dir
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def log_path(self) -> Path:
        p = BASE_DIR / self.log_dir
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def frontend_path(self) -> Path:
        p = BASE_DIR / "frontend"
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()