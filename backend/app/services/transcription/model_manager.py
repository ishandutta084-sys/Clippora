import logging
import re
import threading
from typing import Any, Optional

from app.core.config import settings
from app.services.transcription.profiles import resolve_transcription_profile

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
    _lock = threading.RLock()

    def __new__(cls) -> "WhisperModelManager":
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(WhisperModelManager, cls).__new__(cls)
                cls._instance._model = None
                cls._instance._model_lock = threading.Lock()
                cls._instance._loaded_model_size = None
                cls._instance._loaded_device = None
                cls._instance._loaded_compute_type = None
                cls._instance._loaded_cpu_threads = None
            return cls._instance

    @property
    def is_loaded(self) -> bool:
        """Return True if model weights are currently resident in memory."""
        return self._model is not None

    def get_model(
        self,
        *,
        model_size: Optional[str] = None,
        compute_type: Optional[str] = None,
        cpu_threads: Optional[int] = None,
    ) -> Any:
        """
        Lazily load and return the shared WhisperModel instance.
        Thread-safe; reuses the cached instance if already loaded with matching configuration.
        """
        profile = resolve_transcription_profile(
            settings.transcription_profile,
            fallback_model_size=settings.whisper_model_size,
            fallback_compute_type=settings.whisper_compute_type,
            fallback_beam_size=settings.whisper_beam_size,
            fallback_best_of=settings.whisper_best_of,
            fallback_vad_filter=settings.whisper_vad_filter,
            fallback_condition_on_previous_text=settings.whisper_condition_on_previous_text,
            fallback_cpu_threads=settings.whisper_cpu_threads,
            fallback_chunk_concurrency=settings.transcription_chunk_concurrency,
        )
        target_size = model_size or profile.model_size
        target_device = settings.whisper_device
        target_compute_type = compute_type or profile.compute_type
        target_cpu_threads = cpu_threads if cpu_threads is not None else profile.cpu_threads

        with self._model_lock:
            if (
                self._model is not None
                and self._loaded_model_size == target_size
                and self._loaded_device == target_device
                and self._loaded_compute_type == target_compute_type
                and self._loaded_cpu_threads == target_cpu_threads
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
                    cpu_threads=target_cpu_threads,
                    download_root=str(settings.storage_dir / "models"),
                )
                self._model = model
                self._loaded_model_size = target_size
                self._loaded_device = target_device
                self._loaded_compute_type = target_compute_type
                self._loaded_cpu_threads = target_cpu_threads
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
            self._loaded_cpu_threads = None
            logger.info("Faster-Whisper model unloaded from memory.")


_manager_instance: Optional[WhisperModelManager] = None


def get_whisper_model_manager() -> WhisperModelManager:
    """Access the application-wide WhisperModelManager singleton."""
    global _manager_instance
    with WhisperModelManager._lock:
        if _manager_instance is None:
            _manager_instance = WhisperModelManager()
        return _manager_instance
