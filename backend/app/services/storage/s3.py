"""
Prepared S3-compatible storage adapter interface for future Cloudflare R2 integration.

Phase 9.1 intentionally leaves all network/SDK calls unimplemented (no boto3
dependency, no live R2 connection, no credentials required).
"""

from pathlib import Path
from typing import List, Optional

from app.services.storage.base import (
    StorageBackend,
    StorageObjectInfo,
    validate_storage_key,
)


class S3CompatibleStorageAdapter(StorageBackend):
    """
    Interface stub for future Cloudflare R2 / S3-compatible object storage.

    Future implementation (Phase 9.2+) will map stable storage keys directly
    to bucket object keys and return presigned PUT/GET URLs.
    """

    backend_name = "s3"

    def __init__(
        self,
        bucket: Optional[str] = None,
        endpoint_url: Optional[str] = None,
        region: str = "auto",
    ) -> None:
        self.bucket = bucket
        self.endpoint_url = endpoint_url
        self.region = region

    def _not_connected(self, op: str) -> NotImplementedError:
        return NotImplementedError(
            f"S3/R2 storage operation '{op}' is not connected in Phase 9.1; "
            "configure STORAGE_BACKEND=local."
        )

    def save_bytes(
        self,
        key: str,
        data: bytes,
        content_type: Optional[str] = None,
    ) -> StorageObjectInfo:
        validate_storage_key(key)
        raise self._not_connected("save_bytes")

    def save_file(
        self,
        key: str,
        source_path: Path,
        content_type: Optional[str] = None,
    ) -> StorageObjectInfo:
        validate_storage_key(key)
        raise self._not_connected("save_file")

    def read_bytes(self, key: str) -> bytes:
        validate_storage_key(key)
        raise self._not_connected("read_bytes")

    def exists(self, key: str) -> bool:
        validate_storage_key(key)
        raise self._not_connected("exists")

    def delete(self, key: str) -> bool:
        validate_storage_key(key)
        raise self._not_connected("delete")

    def get_info(self, key: str) -> Optional[StorageObjectInfo]:
        validate_storage_key(key)
        raise self._not_connected("get_info")

    def list_keys(self, prefix: str = "") -> List[str]:
        if prefix:
            validate_storage_key(prefix.rstrip("/"))
        raise self._not_connected("list_keys")

    def get_local_path(self, key: str, *, must_exist: bool = False) -> Path:
        validate_storage_key(key)
        raise self._not_connected("get_local_path")

    def get_download_url(
        self,
        key: str,
        *,
        api_url: Optional[str] = None,
        expires_in_seconds: int = 3600,
    ) -> str:
        validate_storage_key(key)
        raise self._not_connected("get_download_url")
