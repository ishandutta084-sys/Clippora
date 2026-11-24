import logging
import re
import threading
from typing import Any, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)


def _sanitize_error(err: Exception) -> str:
    """Strip filesystem paths from exception strings before surfacing errors."""
    msg = str(err)
    msg = re.sub(r"[A-Za-z]:\\[^\s\"'<>|]+", "<path>", msg)
    msg = re.sub(r"/(?:[\w.-]+/)+[\w.-]+", "<path>", msg)
    return msg[:300]


def is_faster_whisper_available() -> bool:
    """Check if the faster-whisper package can be imported in the current environment."""
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception as e:
        logger.debug(f"faster-whisper is not available: {e}")
        return False


class WhisperModelManager:
    """
    Thread-safe Singleton manager for Faster-Whisper model lifecycle.
    
    Ensures that the model is:
    1. Initialized lazily on first real transcription request (never at application startup).
    2. Loaded once and cached in memory across requests rather than reloaded per video.
    3. Configured for CPU INT8 inference matching Intel i5 13th Gen specifications.
    """

    _instance: Optional["WhisperModelManager"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "WhisperModelManager":
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(WhisperModelManager, cls).__new__(cls)
                cls._instance._model = None
                cls._instance._model_lock = threading.Lock()
                cls._instance._loaded_model_size = None
                cls._instance._loaded_device = None
                cls._instance._loaded_compute_type = None
            return cls._instance

    @property
    def is_loaded(self) -> bool:
        """Return True if model weights are currently resident in memory."""
        return self._model is not None

    def get_model(self) -> Any:
        """
        Lazily load and return the shared WhisperModel instance.
        Thread-safe; reuses the cached instance if already loaded with matching configuration.
        """
        target_size = settings.whisper_model_size
        target_device = settings.whisper_device
        target_compute_type = settings.whisper_compute_type

        with self._model_lock:
            if (
                self._model is not None
                and self._loaded_model_size == target_size
                and self._loaded_device == target_device
                and self._loaded_compute_type == target_compute_type
            ):
                return self._model

            try:
                from faster_whisper import WhisperModel
            except Exception as e:
                raise RuntimeError(
                    f"Faster-Whisper library is not importable in this environment: {_sanitize_error(e)}"
                ) from e

            logger.info(
                "Loading Faster-Whisper model '%s' on %s (%s)...",
                target_size,
                target_device,
                target_compute_type,
            )
            try:
                model = WhisperModel(
                    model_size_or_path=target_size,
                    device=target_device,
                    compute_type=target_compute_type,
                    download_root=str(settings.storage_dir / "models"),
                )
                self._model = model
                self._loaded_model_size = target_size
                self._loaded_device = target_device
                self._loaded_compute_type = target_compute_type
                logger.info("Faster-Whisper model '%s' loaded successfully.", target_size)
                return self._model
            except Exception as e:
                sanitized = _sanitize_error(e)
                logger.error("Failed to load Faster-Whisper model '%s': %s", target_size, sanitized)
                lowered = sanitized.lower()
                if any(tok in lowered for tok in ("download", "connection", "timeout", "http", "huggingface", "network")):
                    raise RuntimeError(
                        f"Failed to download Faster-Whisper model '{target_size}': {sanitized}"
                    ) from e
                raise RuntimeError(
                    f"Failed to initialize Faster-Whisper model '{target_size}': {sanitized}"
                ) from e

    def unload_model(self) -> None:
        """Explicitly release model from memory when needed to free RAM."""
        with self._model_lock:
            self._model = None
            self._loaded_model_size = None
            self._loaded_device = None
            self._loaded_compute_type = None
            logger.info("Faster-Whisper model unloaded from memory.")


_manager_instance: Optional[WhisperModelManager] = None


def get_whisper_model_manager() -> WhisperModelManager:
    """Access the application-wide WhisperModelManager singleton."""
    global _manager_instance
    if _manager_instance is None:
        _manager_instance = WhisperModelManager()
    return _manager_instance
