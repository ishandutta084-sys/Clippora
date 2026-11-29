import logging
import math
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

from app.core.config import settings
from app.services.audio_service import verify_audio_file
from app.services.transcription.model_manager import get_whisper_model_manager
from app.services.transcription.profiles import resolve_transcription_profile

logger = logging.getLogger(__name__)


class TranscriptionError(Exception):
    """Base exception for transcription service failures."""


class AudioValidationError(TranscriptionError):
    """Raised when the input audio file is missing, outside audio storage, or invalid WAV."""


class UnsupportedLanguageError(TranscriptionError):
    """Raised when an invalid or unsupported language code is requested."""


class ModelInitializationError(TranscriptionError):
    """Raised when Faster-Whisper model download or initialization fails."""


class TranscriptionExecutionError(TranscriptionError):
    """Raised when transcription inference fails or returns invalid segment data."""


class EmptyTranscriptError(TranscriptionError):
    """Raised when audio yields no recognizable speech and raise_on_empty=True."""


@dataclass(frozen=True)
class TranscriptSegment:
    """Single recognized speech segment with preserved Faster-Whisper timestamps."""

    start: float
    end: float
    text: str
    avg_logprob: float
    no_speech_prob: float


@dataclass(frozen=True)
class TranscriptMetadata:
    """Metadata describing the transcription run and detected audio properties."""

    detected_language: Optional[str]
    language_probability: Optional[float]
    audio_duration: float
    processing_duration: float


@dataclass(frozen=True)
class TranscriptionResult:
    """Complete structured output from local Faster-Whisper transcription."""

    metadata: TranscriptMetadata
    segments: List[TranscriptSegment]
    has_speech: bool

    def to_dict(self) -> Dict[str, Any]:
        """Serialize transcription result into a plain JSON-compatible dictionary."""
        return {
            "metadata": asdict(self.metadata),
            "segments": [asdict(seg) for seg in self.segments],
            "has_speech": self.has_speech,
        }


def _sanitize_error_message(message: str) -> str:
    """Remove any internal machine paths from error messages."""
    cleaned = re.sub(r"[A-Za-z]:\\[^\s\"'<>|]+", "<path>", message)
    cleaned = re.sub(r"/(?:[\w.-]+/)+[\w.-]+", "<path>", cleaned)
    return cleaned[:300]


def _get_supported_language_codes() -> set[str]:
    """Return the set of language codes supported by Faster-Whisper."""
    try:
        from faster_whisper.tokenizer import _LANGUAGE_CODES

        return set(_LANGUAGE_CODES)
    except Exception:
        # Fallback minimal set if tokenizer metadata cannot be imported
        return {"en"}


def validate_language_code(language: Optional[str]) -> Optional[str]:
    """Validate and normalize an optional language override."""
    if language is None:
        return None

    normalized = language.strip().lower()
    if not normalized:
        raise UnsupportedLanguageError("Language override cannot be an empty string.")

    supported = _get_supported_language_codes()
    if normalized not in supported:
        raise UnsupportedLanguageError(
            f"Unsupported transcription language '{normalized}'."
        )

    return normalized


def validate_audio_input(audio_path: Union[str, Path]) -> Path:
    """
    Validate that the audio path exists inside settings.audio_dir and conforms to
    the expected 16 kHz mono pcm_s16le WAV format.
    """
    candidate = Path(audio_path)
    allowed_audio_dir = settings.audio_dir.resolve()

    try:
        resolved_audio = candidate.resolve(strict=True)
    except FileNotFoundError as exc:
        raise AudioValidationError("Audio file does not exist on disk.") from exc
    except Exception as exc:
        raise AudioValidationError("Invalid audio file path.") from exc

    if not resolved_audio.is_relative_to(allowed_audio_dir):
        raise AudioValidationError(
            "Audio path is outside the configured audio storage directory."
        )

    if not resolved_audio.is_file():
        raise AudioValidationError("Audio path is not a regular file.")

    is_valid, verify_err = verify_audio_file(resolved_audio)
    if not is_valid:
        raise AudioValidationError(
            f"Invalid audio format: {_sanitize_error_message(verify_err or 'Verification failed.')}"
        )

    return resolved_audio


def _parse_and_validate_segment(raw_segment: Any) -> TranscriptSegment:
    """Convert a Faster-Whisper segment object into TranscriptSegment without altering text or timestamps."""
    try:
        start = float(raw_segment.start)
        end = float(raw_segment.end)
        text = str(raw_segment.text)
        avg_logprob = float(getattr(raw_segment, "avg_logprob", 0.0))
        no_speech_prob = float(getattr(raw_segment, "no_speech_prob", 0.0))
    except (AttributeError, TypeError, ValueError) as exc:
        raise TranscriptionExecutionError(
            "Transcription engine returned malformed segment data."
        ) from exc

    if not (math.isfinite(start) and math.isfinite(end)):
        raise TranscriptionExecutionError(
            "Invalid segment timestamps: non-finite timestamp values."
        )

    if start < 0.0 or end < start:
        raise TranscriptionExecutionError(
            "Invalid segment timestamps: segment end precedes start or is negative."
        )

    return TranscriptSegment(
        start=start,
        end=end,
        text=text,
        avg_logprob=avg_logprob,
        no_speech_prob=no_speech_prob,
    )


def transcribe_audio_file(
    audio_path: Union[str, Path],
    language: Optional[str] = None,
    beam_size: Optional[int] = None,
    vad_filter: Optional[bool] = None,
    raise_on_empty: bool = False,
    progress_callback: Optional[Callable[[float, float], None]] = None,
) -> TranscriptionResult:
    """
    Synchronous Faster-Whisper transcription service suitable for worker/thread-pool execution.

    Validates the WAV file on disk, lazily loads/reuses the singleton CPU INT8 model,
    streams segments from Faster-Whisper's generator without loading the WAV into memory,
    and returns structured metadata + segments with preserved timestamps.
    """
    resolved_audio = validate_audio_input(audio_path)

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

    effective_language = validate_language_code(
        language if language is not None else settings.whisper_language
    )
    effective_beam_size = beam_size if beam_size is not None else profile.beam_size
    effective_vad_filter = vad_filter if vad_filter is not None else profile.vad_filter
    effective_best_of = profile.best_of
    effective_cond_prev = profile.condition_on_previous_text

    if effective_beam_size < 1:
        raise TranscriptionExecutionError("Beam size must be at least 1.")

    manager = get_whisper_model_manager()
    try:
        model = manager.get_model()
    except Exception as exc:
        raise ModelInitializationError(
            _sanitize_error_message(str(exc)) or "Failed to initialize Whisper model."
        ) from exc

    start_time = time.perf_counter()
    segments: List[TranscriptSegment] = []

    try:
        raw_segments_iter, info = model.transcribe(
            str(resolved_audio),
            language=effective_language,
            beam_size=effective_beam_size,
            best_of=effective_best_of,
            condition_on_previous_text=effective_cond_prev,
            vad_filter=effective_vad_filter,
            word_timestamps=False,
        )

        total_audio_dur = float(getattr(info, "duration", 0.0) or 0.0)
        last_reported_at = 0.0

        # Consume the generator so inference executes and timing reflects full work
        for raw_seg in raw_segments_iter:
            seg = _parse_and_validate_segment(raw_seg)
            segments.append(seg)
            if progress_callback is not None and total_audio_dur > 0.0:
                now = time.monotonic()
                if now - last_reported_at >= 1.0:
                    last_reported_at = now
                    try:
                        progress_callback(min(seg.end, total_audio_dur), total_audio_dur)
                    except Exception:
                        pass
    except TranscriptionError:
        raise
    except Exception as exc:
        raise TranscriptionExecutionError(
            f"Transcription failed: {_sanitize_error_message(str(exc))}"
        ) from exc

    processing_duration = round(time.perf_counter() - start_time, 4)

    detected_language = getattr(info, "language", effective_language)
    raw_prob = getattr(info, "language_probability", None)
    language_probability = float(raw_prob) if raw_prob is not None else None
    raw_duration = getattr(info, "duration", 0.0)
    audio_duration = float(raw_duration) if raw_duration is not None else 0.0

    has_speech = any(seg.text.strip() for seg in segments)
    if not has_speech and raise_on_empty:
        raise EmptyTranscriptError("No recognizable speech detected in audio.")

    metadata = TranscriptMetadata(
        detected_language=detected_language,
        language_probability=language_probability,
        audio_duration=audio_duration,
        processing_duration=processing_duration,
    )

    return TranscriptionResult(
        metadata=metadata,
        segments=segments,
        has_speech=has_speech,
    )
