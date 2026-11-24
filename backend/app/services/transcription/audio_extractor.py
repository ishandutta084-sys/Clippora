from pathlib import Path
from typing import Tuple, Optional
from app.services.audio_service import extract_audio_from_video


def extract_audio_for_transcription(
    video_path: Path,
    output_audio_path: Optional[Path] = None,
    timeout: float = 60.0,
) -> Tuple[bool, Optional[Path], Optional[str]]:
    """
    Delegate audio extraction to the core audio extraction service.
    Extracts 16kHz mono 16-bit PCM WAV audio from video files via FFmpeg.
    """
    return extract_audio_from_video(
        video_path=video_path,
        output_path=output_audio_path,
        timeout=timeout,
    )
