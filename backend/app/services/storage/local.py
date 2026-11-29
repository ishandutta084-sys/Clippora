"""
Local filesystem implementation of StorageBackend.

Preserves Clippora's existing ``storage/{videos,thumbnails,rendered,exports,...}``
directory layout so all existing uploads, clips, thumbnails, and ZIP exports
remain accessible without migration.
"""

import shutil
from pathlib import Path
from typing import List, Optional

from app.core.config import settings
from app.services.storage.base import (
    InvalidStorageKeyError,
    StorageBackend,
    StorageNotFoundError,
    StorageObjectInfo,
    validate_storage_key,
)


class LocalStorageBackend(StorageBackend):
    """Stores objects under the configured local ``STORAGE_DIR``."""

    backend_name = "local"

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        self._base_dir = base_dir

    @property
    def base_dir(self) -> Path:
        return (self._base_dir or settings.storage_dir).resolve()

    def _resolve_key(self, key: str) -> Path:
        normalized = validate_storage_key(key)
        root = self.base_dir
        target = (root / normalized).resolve()
        if not target.is_relative_to(root):
            raise InvalidStorageKeyError(f"Storage key escapes base directory: '{key}'.")
        return target

    def get_local_path(self, key: str, *, must_exist: bool = False) -> Path:
        target = self._resolve_key(key)
        if must_exist and not target.is_file():
            raise StorageNotFoundError(f"Storage object not found: '{key}'.")
        return target

    def save_bytes(
        self,
        key: str,
        data: bytes,
        content_type: Optional[str] = None,
    ) -> StorageObjectInfo:
        target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return StorageObjectInfo(
            key=validate_storage_key(key),
            size_bytes=target.stat().st_size,
            content_type=content_type,
            exists=True,
        )

    def save_file(
        self,
        key: str,
        source_path: Path,
        content_type: Optional[str] = None,
    ) -> StorageObjectInfo:
        src = Path(source_path).resolve()
        if not src.is_file():
            raise StorageNotFoundError(f"Source file does not exist: '{source_path}'.")
        target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        if src != target:
            shutil.copyfile(src, target)
        return StorageObjectInfo(
            key=validate_storage_key(key),
            size_bytes=target.stat().st_size,
            content_type=content_type,
            exists=True,
        )

    def read_bytes(self, key: str) -> bytes:
        target = self.get_local_path(key, must_exist=True)
        return target.read_bytes()

    def exists(self, key: str) -> bool:
        target = self._resolve_key(key)
        return target.is_file()

    def delete(self, key: str) -> bool:
        target = self._resolve_key(key)
        if target.is_file():
            target.unlink(missing_ok=True)
            return True
        return False

    def get_info(self, key: str) -> Optional[StorageObjectInfo]:
        target = self._resolve_key(key)
        if not target.is_file():
            return None
        return StorageObjectInfo(
            key=validate_storage_key(key),
            size_bytes=target.stat().st_size,
            exists=True,
        )

    def list_keys(self, prefix: str = "") -> List[str]:
        root = self.base_dir
        if not root.exists():
            return []

        if prefix:
            norm_prefix = validate_storage_key(prefix.rstrip("/"))
            search_root = self._resolve_key(norm_prefix)
            if not search_root.exists():
                return []
        else:
            search_root = root

        if search_root.is_file():
            return [search_root.relative_to(root).as_posix()]

        keys: List[str] = []
        for item in sorted(search_root.rglob("*")):
            if item.is_file():
                keys.append(item.relative_to(root).as_posix())
        return keys

    def get_download_url(
        self,
        key: str,
        *,
        api_url: Optional[str] = None,
        expires_in_seconds: int = 3600,
    ) -> str:
        normalized = validate_storage_key(key)
        if api_url:
            return api_url
        return f"/storage/{normalized}"
