import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Iterable, List, Optional, Union

from app.services.transcription_service import TranscriptionResult


class TranscriptValidationError(ValueError):
    """Raised when transcription metadata or segment timestamps fail validation."""


@dataclass(frozen=True)
class FormattedSegment:
    """Validated and normalized transcript segment ready for persistence."""

    segment_index: int
    start_time: float
    end_time: float
    text: str
    avg_log_probability: Optional[float]
    no_speech_probability: Optional[float]


@dataclass(frozen=True)
class FormattedTranscript:
    """Validated transcript metadata, ordered segments, and joined full text."""

    language: Optional[str]
    language_probability: Optional[float]
    audio_duration: float
    processing_duration: float
    full_text: str
    segments: List[FormattedSegment]

    def to_dict(self) -> Dict[str, Any]:
        """Serialize formatted transcript into a plain dictionary."""
        return {
            "language": self.language,
            "language_probability": self.language_probability,
            "audio_duration": self.audio_duration,
            "processing_duration": self.processing_duration,
            "full_text": self.full_text,
            "segments": [asdict(seg) for seg in self.segments],
        }


def _to_finite_float(value: Any, field_name: str, *, allow_none: bool = False) -> Optional[float]:
    """Safely normalize numeric values to finite floats, rejecting bools and NaN/Inf."""
    if value is None:
        if allow_none:
            return None
        raise TranscriptValidationError(f"Missing required numeric field '{field_name}'.")
    if isinstance(value, bool):
        raise TranscriptValidationError(f"Invalid boolean value for numeric field '{field_name}'.")
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise TranscriptValidationError(f"Invalid numeric value for '{field_name}'.") from exc
    if not math.isfinite(num):
        raise TranscriptValidationError(f"Non-finite numeric value for '{field_name}'.")
    return num


def _extract_attr_or_key(obj: Any, *names: str, default: Any = None) -> Any:
    """Read a field from either a dict or an object attribute."""
    for name in names:
        if isinstance(obj, dict) and name in obj:
            return obj[name]
        if hasattr(obj, name):
            return getattr(obj, name)
    return default


def format_and_validate_transcript(
    transcription: Union[TranscriptionResult, Dict[str, Any]],
) -> FormattedTranscript:
    """
    Validate transcription metadata and segment timestamps, preserve segment ordering
    and original recognized text, and build full_text in chronological order.
    """
    if isinstance(transcription, TranscriptionResult):
        raw_meta: Any = transcription.metadata
        raw_segments: Iterable[Any] = transcription.segments
    elif isinstance(transcription, dict):
        raw_meta = transcription.get("metadata")
        if raw_meta is None:
            raise TranscriptValidationError("Transcription payload is missing 'metadata'.")
        raw_segments = transcription.get("segments")
        if raw_segments is None:
            raise TranscriptValidationError("Transcription payload is missing 'segments'.")
    else:
        raise TranscriptValidationError("Unsupported transcription payload type.")

    raw_language = _extract_attr_or_key(raw_meta, "detected_language", "language")
    language: Optional[str] = None
    if raw_language is not None:
        lang_str = str(raw_language).strip()
        language = lang_str if lang_str else None

    language_probability = _to_finite_float(
        _extract_attr_or_key(raw_meta, "language_probability"),
        "language_probability",
        allow_none=True,
    )
    if language_probability is not None and not (0.0 <= language_probability <= 1.0):
        raise TranscriptValidationError("language_probability must be between 0.0 and 1.0.")

    audio_duration = _to_finite_float(
        _extract_attr_or_key(raw_meta, "audio_duration"),
        "audio_duration",
    )
    assert audio_duration is not None
    if audio_duration < 0.0:
        raise TranscriptValidationError("audio_duration must be non-negative.")

    processing_duration = _to_finite_float(
        _extract_attr_or_key(raw_meta, "processing_duration"),
        "processing_duration",
    )
    assert processing_duration is not None
    if processing_duration < 0.0:
        raise TranscriptValidationError("processing_duration must be non-negative.")

    formatted_segments: List[FormattedSegment] = []
    text_parts: List[str] = []
    prev_start: Optional[float] = None

    for idx, raw_seg in enumerate(raw_segments):
        start_time = _to_finite_float(
            _extract_attr_or_key(raw_seg, "start_time", "start"),
            f"segments[{idx}].start_time",
        )
        end_time = _to_finite_float(
            _extract_attr_or_key(raw_seg, "end_time", "end"),
            f"segments[{idx}].end_time",
        )
        assert start_time is not None and end_time is not None

        if start_time < 0.0:
            raise TranscriptValidationError(
                f"Invalid segment {idx}: start_time ({start_time}) must be non-negative."
            )
        if end_time <= start_time:
            raise TranscriptValidationError(
                f"Invalid segment {idx}: end_time ({end_time}) must be greater than start_time ({start_time})."
            )
        if prev_start is not None and start_time < prev_start:
            raise TranscriptValidationError(
                f"Invalid segment {idx}: segments must be in chronological order."
            )
        prev_start = start_time

        raw_text = _extract_attr_or_key(raw_seg, "text")
        if raw_text is None:
            raise TranscriptValidationError(f"Invalid segment {idx}: missing 'text'.")
        text = str(raw_text)

        avg_log_prob = _to_finite_float(
            _extract_attr_or_key(raw_seg, "avg_log_probability", "avg_logprob"),
            f"segments[{idx}].avg_log_probability",
            allow_none=True,
        )
        no_speech_prob = _to_finite_float(
            _extract_attr_or_key(raw_seg, "no_speech_probability", "no_speech_prob"),
            f"segments[{idx}].no_speech_probability",
            allow_none=True,
        )

        formatted_segments.append(
            FormattedSegment(
                segment_index=idx,
                start_time=start_time,
                end_time=end_time,
                text=text,
                avg_log_probability=avg_log_prob,
                no_speech_probability=no_speech_prob,
            )
        )

        stripped = text.strip()
        if stripped:
            text_parts.append(stripped)

    full_text = " ".join(text_parts)

    return FormattedTranscript(
        language=language,
        language_probability=language_probability,
        audio_duration=audio_duration,
        processing_duration=processing_duration,
        full_text=full_text,
        segments=formatted_segments,
    )
