import logging
from pathlib import Path


logger = logging.getLogger(__name__)

STORAGE_ROOT = Path(__file__).resolve().parent / "storage"


def resolve_storage_path(storage_path):
    path = (STORAGE_ROOT / storage_path).resolve()

    if not path.is_relative_to(STORAGE_ROOT.resolve()):
        raise ValueError("Invalid storage path.")

    return path


def collect_asset_paths(asset):
    paths = [asset.storage_path]

    for version in asset.versions:
        paths.append(version.storage_path)

    return paths


def collect_project_paths(project):
    paths = []

    for asset in project.assets:
        paths.extend(collect_asset_paths(asset))

    return paths


def delete_storage_files(storage_paths):
    failed_count = 0

    for storage_path in dict.fromkeys(storage_paths):
        try:
            file_path = resolve_storage_path(storage_path)
            file_path.unlink(missing_ok=True)

        except (OSError, ValueError):
            failed_count += 1
            logger.exception("Storage file cleanup failed.")

    return failed_count