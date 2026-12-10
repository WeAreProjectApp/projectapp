import os
import stat

from django.conf import settings
from django.core.files.base import ContentFile
from django.utils.module_loading import import_string


def _saved_modes(alias, tmp_path):
    config = settings.STORAGES[alias]
    storage_class = import_string(config['BACKEND'])
    options = {**config['OPTIONS'], 'location': tmp_path}
    storage = storage_class(**options)

    previous_umask = os.umask(0o022)
    try:
        saved_name = storage.save('new/sample.bin', ContentFile(b'test'))
    finally:
        os.umask(previous_umask)

    return (
        stat.S_IMODE(os.stat(tmp_path / saved_name).st_mode),
        stat.S_IMODE(os.stat(tmp_path / 'new').st_mode),
    )


def test_dbbackup_creates_owner_only_files_and_directories(tmp_path):
    """Removing the backup modes produces 0o644 dumps and 0o755 directories."""
    file_mode, directory_mode = _saved_modes('dbbackup', tmp_path)
    assert file_mode == 0o600
    assert directory_mode == 0o700


def test_private_creates_owner_only_files_and_directories(tmp_path):
    """Missing modes give 0o644 files and 0o755 directories. To enable VIDEO_USE_X_ACCEL_REDIRECT,
    revisit both modes and add an internal nginx location with read access for nginx."""
    file_mode, directory_mode = _saved_modes('private', tmp_path)
    assert file_mode == 0o600
    assert directory_mode == 0o700
