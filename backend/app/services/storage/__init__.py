"""
Storage backend factory and public exports.
"""

from typing import Optional

from app.core.config import settings
from app.services.storage.base import (
    InvalidStorageKeyError,
    StorageBackend,
    StorageConfigurationError,
    StorageError,
    StorageNotFoundError,
    StorageObjectInfo,
    build_audio_key,
    build_clip_key,
    build_export_key,
    build_subtitle_key,
    build_thumbnail_key,
    build_video_key,
    validate_storage_key,
)
from app.services.storage.local import LocalStorageBackend
from app.services.storage.s3 import S3CompatibleStorageAdapter

_local_storage_singleton: Optional[LocalStorageBackend] = None


def get_storage_backend() -> StorageBackend:
    """Return the active StorageBackend instance based on ``settings.storage_backend``."""
    global _local_storage_singleton
    backend = (settings.storage_backend or "").strip().lower()
    if backend == "local":
        if _local_storage_singleton is None:
            _local_storage_singleton = LocalStorageBackend()
        return _local_storage_singleton
    raise StorageConfigurationError(
        f"Unsupported STORAGE_BACKEND='{settings.storage_backend}'. "
        "Supported backends in Phase 9.1: 'local'."
    )


__all__ = [
    "InvalidStorageKeyError",
    "LocalStorageBackend",
    "S3CompatibleStorageAdapter",
    "StorageBackend",
    "StorageConfigurationError",
    "StorageError",
    "StorageNotFoundError",
    "StorageObjectInfo",
    "build_audio_key",
    "build_clip_key",
    "build_export_key",
    "build_subtitle_key",
    "build_thumbnail_key",
    "build_video_key",
    "get_storage_backend",
    "validate_storage_key",
]
