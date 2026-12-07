import os
from pathlib import Path
from uuid import UUID

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_DATA_DIR = Path.home() / ".local/share/gestor-anuncios"
DEFAULT_TENANT_ID = UUID("00000000-0000-0000-0000-000000000001")


def _bootstrap_data_dir() -> Path:
    """Resolve DATA_DIR before loading .env (bootstrap problem).

    Priority:
    1. GESTOR_DATA_DIR env var (explicit override).
    2. ~/.local/share/gestor-anuncios (Linux/WSL default).
    """
    raw = os.environ.get("GESTOR_DATA_DIR", "").strip()
    return Path(raw).expanduser().resolve() if raw else DEFAULT_DATA_DIR


DATA_DIR = _bootstrap_data_dir()
ENV_FILE = DATA_DIR / ".env"
if not ENV_FILE.is_file():
    # Fallback for installations that have not migrated yet.
    ENV_FILE = BASE_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str
    # Admin URL for Alembic; falls back to DATABASE_URL when unset.
    migration_database_url: str | None = None
    postgres_app_password: str | None = None
    upload_dir: str = "uploads"
    max_img_mb: int = 5
    max_imgs: int = 999
    max_image_pixels: int = 50_000_000
    log_dir: str = "logs"
    user_phone: str

    # Security / local operation
    api_key: str | None = None
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"
    enable_open_folder: bool = True
    debug_errors: bool = True

    # Auth / multi-tenant (legacy keeps the current single-user app working)
    auth_mode: str = "legacy"  # legacy | required
    jwt_secret: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    auth_cookie_secure: bool = False
    worker_token: str | None = None

    @property
    def data_dir(self) -> Path:
        return DATA_DIR

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def base_dir(self) -> Path:
        return BASE_DIR

    def _resolve_runtime_dir(self, configured: str) -> Path:
        """Resolve a runtime directory with legacy fallback.

        After migration, the directory lives under DATA_DIR. Before migration
        (or if DATA_DIR is empty), an existing legacy directory inside the
        repository is used so the app keeps working without downtime.
        """
        raw = Path(configured).expanduser()
        candidate = raw if raw.is_absolute() else DATA_DIR / raw
        legacy = raw if raw.is_absolute() else BASE_DIR / raw

        if candidate.exists():
            return candidate
        if legacy.exists():
            return legacy
        candidate.mkdir(parents=True, exist_ok=True)
        return candidate

    @property
    def upload_path(self) -> Path:
        p = self._resolve_runtime_dir(self.upload_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def log_path(self) -> Path:
        p = self._resolve_runtime_dir(self.log_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def backup_path(self) -> Path:
        p = DATA_DIR / "backups"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def frontend_path(self) -> Path:
        p = BASE_DIR / "frontend"
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
