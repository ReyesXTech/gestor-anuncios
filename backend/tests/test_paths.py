"""Los datos de runtime deben vivir fuera del repositorio."""

from app.config import settings


def test_data_dir_is_outside_repo():
    assert settings.data_dir.is_absolute()
    assert settings.data_dir != settings.base_dir
    assert settings.base_dir not in settings.data_dir.parents


def test_runtime_paths_are_absolute_and_exist():
    for path in (settings.upload_path, settings.log_path, settings.backup_path):
        assert path.is_absolute()
        assert path.exists()
