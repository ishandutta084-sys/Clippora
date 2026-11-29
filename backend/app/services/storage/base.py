"""
Provider-independent storage abstraction and stable storage key helpers.

Phase 9.1 introduces this interface so Clippora can support local filesystem
storage today while preparing a clean boundary for future S3/Cloudflare R2
integration without altering existing API contracts.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


class StorageError(Exception):
    """Base exception for storage backend failures."""


class InvalidStorageKeyError(StorageError):
    """Raised when a storage key is malformed or attempts path traversal."""


class StorageNotFoundError(StorageError):
    """Raised when a requested object does not exist in storage."""


class StorageConfigurationError(StorageError):
    """Raised when the configured storage backend is invalid or unsupported."""


@dataclass(frozen=True)
class StorageObjectInfo:
    """Metadata describing a stored object."""

    key: str
    size_bytes: int
    content_type: Optional[str] = None
    exists: bool = True


def validate_storage_key(key: str) -> str:
    """
    Validate and normalize a provider-independent storage key.

    Storage keys use forward-slash relative segments (e.g. ``videos/<id>.mp4``)
    and must never contain backslashes, null bytes, leading slashes, drive
    letters, or ``..`` traversal segments.
    """
    if not isinstance(key, str) or not key.strip():
        raise InvalidStorageKeyError("Storage key must be a non-empty string.")

    normalized = key.strip()
    if "\x00" in normalized or "\\" in normalized:
        raise InvalidStorageKeyError(f"Invalid characters in storage key: '{key}'.")
    if normalized.startswith("/") or (len(normalized) >= 2 and normalized[1] == ":"):
        raise InvalidStorageKeyError(f"Storage key must be relative: '{key}'.")

    parts = [part for part in normalized.split("/") if part != ""]
    if not parts or any(part in (".", "..") for part in parts):
        raise InvalidStorageKeyError(f"Invalid path segment in storage key: '{key}'.")

    return "/".join(parts)


def _safe_filename(filename: str) -> str:
    name = Path(filename).name.strip()
    if not name or name in (".", "..") or "/" in name or "\\" in name:
        raise InvalidStorageKeyError(f"Invalid filename for storage key: '{filename}'.")
    return name


def build_video_key(stored_filename: str) -> str:
    """Return the stable storage key for an uploaded or ingested source video."""
    return validate_storage_key(f"videos/{_safe_filename(stored_filename)}")


def build_thumbnail_key(thumbnail_filename: str) -> str:
    """Return the stable storage key for a video or clip thumbnail."""
    return validate_storage_key(f"thumbnails/{_safe_filename(thumbnail_filename)}")


def build_clip_key(clip_filename: str) -> str:
    """Return the stable storage key for a rendered vertical clip."""
    return validate_storage_key(f"rendered/{_safe_filename(clip_filename)}")


def build_export_key(export_filename: str) -> str:
    """Return the stable storage key for a batch ZIP export archive."""
    return validate_storage_key(f"exports/{_safe_filename(export_filename)}")


def build_audio_key(audio_filename: str) -> str:
    """Return the stable storage key for extracted audio."""
    return validate_storage_key(f"audio/{_safe_filename(audio_filename)}")


def build_subtitle_key(subtitle_filename: str) -> str:
    """Return the stable storage key for generated subtitle files."""
    return validate_storage_key(f"subtitles/{_safe_filename(subtitle_filename)}")


class StorageBackend(ABC):
    """Provider-independent object storage interface for Clippora."""

    backend_name: str = "abstract"

    @abstractmethod
    def save_bytes(
        self,
        key: str,
        data: bytes,
        content_type: Optional[str] = None,
    ) -> StorageObjectInfo:
        """Persist raw bytes at ``key`` and return object metadata."""

    @abstractmethod
    def save_file(
        self,
        key: str,
        source_path: Path,
        content_type: Optional[str] = None,
    ) -> StorageObjectInfo:
        """Persist a local file at ``key`` and return object metadata."""

    @abstractmethod
    def read_bytes(self, key: str) -> bytes:
        """Read and return raw bytes for ``key``."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Return ``True`` if ``key`` exists in storage."""

    @abstractmethod
    def delete(self, key: str) -> bool:
        """Delete ``key`` if present. Returns ``True`` if an object was removed."""

    @abstractmethod
    def get_info(self, key: str) -> Optional[StorageObjectInfo]:
        """Return metadata for ``key``, or ``None`` if not found."""

    @abstractmethod
    def list_keys(self, prefix: str = "") -> List[str]:
        """List storage keys matching an optional forward-slash prefix."""

    @abstractmethod
    def get_local_path(self, key: str, *, must_exist: bool = False) -> Path:
        """
        Resolve ``key`` to a local filesystem Path when supported by the backend.

        Future remote backends may materialize a local temp cache or raise
        ``NotImplementedError`` when direct filesystem paths are unavailable.
        """

    @abstractmethod
    def get_download_url(
        self,
        key: str,
        *,
        api_url: Optional[str] = None,
        expires_in_seconds: int = 3600,
    ) -> str:
        """
        Return a usable download URL (or API route) for ``key``.

        Local storage returns the caller-provided ``api_url`` (or a relative
        ``/storage/...`` reference); future S3/R2 backends return a presigned URL.
        """
