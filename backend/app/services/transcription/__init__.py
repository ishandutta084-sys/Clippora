"""
Transcription Service Module for Clippora.
Provides modular components for audio extraction, Whisper model lifecycle management,
non-blocking transcription execution, and transcript formatting.
"""

from app.services.transcription.model_manager import (
    WhisperModelManager,
    get_whisper_model_manager,
    is_faster_whisper_available,
)
from app.services.transcription.audio_extractor import extract_audio_for_transcription
from app.services.transcription.transcriber import transcribe_audio
from app.services.transcription.formatter import format_transcript

__all__ = [
    "WhisperModelManager",
    "get_whisper_model_manager",
    "is_faster_whisper_available",
    "extract_audio_for_transcription",
    "transcribe_audio",
    "format_transcript",
]
