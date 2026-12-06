"""Rutas de datos de la automatización.

Los datos reales viven fuera del repositorio, en GESTOR_DATA_DIR
(por defecto ~/.local/share/gestor-anuncios). Si esa ubicación todavía no
existe, se mantiene un fallback a las rutas antiguas dentro de automation/
para no romper instalaciones sin migrar.
"""
import os
from pathlib import Path

AUTOMATION_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = AUTOMATION_DIR.parent
DEFAULT_DATA_DIR = Path.home() / ".local/share/gestor-anuncios"


def data_dir() -> Path:
    raw = os.environ.get("GESTOR_DATA_DIR", "").strip()
    return Path(raw).expanduser() if raw else DEFAULT_DATA_DIR


def _candidate_or_legacy(name: str, legacy: Path) -> Path:
    candidate = data_dir() / name
    if candidate.exists():
        return candidate
    if legacy.exists():
        return legacy
    return candidate


def runtime_dir(name: str, legacy: Path) -> Path:
    path = _candidate_or_legacy(name, legacy)
    path.mkdir(parents=True, exist_ok=True)
    return path


def runtime_file(name: str, legacy: Path) -> Path:
    path = _candidate_or_legacy(name, legacy)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def chrome_profile_dir() -> Path:
    return runtime_dir("chrome_profile", AUTOMATION_DIR / "chrome_profile")


def uploads_dir() -> Path:
    return runtime_dir("uploads", PROJECT_ROOT / "uploads")


def automation_logs_dir() -> Path:
    return runtime_dir("automation/logs", AUTOMATION_DIR / "logs")


def state_file(name: str) -> Path:
    return runtime_file(name, AUTOMATION_DIR / name)
