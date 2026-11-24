from pathlib import Path
from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Base directory resolved reliably to the backend root directory
BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    app_name: str = "Clippora"
    app_version: str = "0.1.0"
    debug: bool = True

    # Storage Configuration
    storage_dir: Path = Field(
        default=BASE_DIR / "storage",
        validation_alias="STORAGE_DIR",
        description="Base directory for managed local media storage",
    )
    max_upload_size_mb: int = Field(
        default=2048,
        validation_alias="MAX_UPLOAD_SIZE_MB",
        description="Maximum allowed video upload size in megabytes",
    )
    allowed_extensions: list[str] = Field(
        default=[".mp4"],
        validation_alias="ALLOWED_EXTENSIONS",
        description="List of supported video file extensions (MP4 only for MVP)",
    )

    # Subprocess timeouts
    ffprobe_timeout_seconds: float = Field(
        default=30.0,
        validation_alias="FFPROBE_TIMEOUT_SECONDS",
        description="Timeout in seconds for FFprobe metadata extraction",
    )
    ffmpeg_timeout_seconds: float = Field(
        default=30.0,
        validation_alias="FFMPEG_TIMEOUT_SECONDS",
        description="Timeout in seconds for FFmpeg thumbnail generation",
    )
    ffmpeg_audio_timeout_seconds: float = Field(
        default=60.0,
        validation_alias="FFMPEG_AUDIO_TIMEOUT_SECONDS",
        description="Timeout in seconds for FFmpeg audio extraction",
    )

    # YouTube Ingestion Configuration
    youtube_max_duration_seconds: int = Field(
        default=7200,
        validation_alias="YOUTUBE_MAX_DURATION_SECONDS",
        description="Maximum allowed duration in seconds for YouTube ingestion (default 2 hours / 7200s)",
    )
    youtube_max_size_mb: int = Field(
        default=2048,
        validation_alias="YOUTUBE_MAX_SIZE_MB",
        description="Maximum allowed estimated size in MB for YouTube downloads",
    )
    youtube_download_timeout_seconds: int = Field(
        default=120,
        validation_alias="YOUTUBE_DOWNLOAD_TIMEOUT_SECONDS",
        description="Timeout in seconds for YouTube socket operations",
    )
    youtube_retry_count: int = Field(
        default=2,
        validation_alias="YOUTUBE_RETRY_COUNT",
        description="Number of retries for YouTube download requests",
    )

    # Faster-Whisper Transcription Configuration (Phase 3)
    whisper_model_size: str = Field(
        default="small",
        validation_alias="WHISPER_MODEL_SIZE",
        description="Faster-Whisper model size (e.g. tiny, base, small, medium, large-v3)",
    )
    whisper_device: str = Field(
        default="cpu",
        validation_alias="WHISPER_DEVICE",
        description="Hardware inference device for transcription (cpu)",
    )
    whisper_compute_type: str = Field(
        default="int8",
        validation_alias="WHISPER_COMPUTE_TYPE",
        description="Quantized computation precision for CPU inference (int8)",
    )
    whisper_language: Optional[str] = Field(
        default=None,
        validation_alias="WHISPER_LANGUAGE",
        description="Spoken language code for transcription (None for automatic detection)",
    )
    whisper_beam_size: int = Field(
        default=5,
        validation_alias="WHISPER_BEAM_SIZE",
        description="Beam size for transcription decoding search",
    )
    whisper_vad_filter: bool = Field(
        default=True,
        validation_alias="WHISPER_VAD_FILTER",
        description="Enable Silero VAD speech filter to suppress non-speech intervals",
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # Managed storage subdirectory paths
    @property
    def videos_dir(self) -> Path:
        return self.storage_dir / "videos"

    @property
    def thumbnails_dir(self) -> Path:
        return self.storage_dir / "thumbnails"

    @property
    def audio_dir(self) -> Path:
        return self.storage_dir / "audio"

    @property
    def uploads_dir(self) -> Path:
        return self.storage_dir / "uploads"

    @property
    def temp_dir(self) -> Path:
        return self.storage_dir / "temp"

    @property
    def exports_dir(self) -> Path:
        return self.storage_dir / "exports"

    @property
    def db_path(self) -> Path:
        return self.storage_dir / "clippora.db"

    # Direct uppercase property aliases
    @property
    def STORAGE_DIR(self) -> Path:
        return self.storage_dir

    @property
    def MAX_UPLOAD_SIZE_MB(self) -> int:
        return self.max_upload_size_mb

    @property
    def ALLOWED_EXTENSIONS(self) -> list[str]:
        return self.allowed_extensions

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def youtube_max_size_bytes(self) -> int:
        return self.youtube_max_size_mb * 1024 * 1024

    def init_storage(self) -> None:
        """Create storage directories if they do not exist."""
        for directory in [
            self.storage_dir,
            self.videos_dir,
            self.thumbnails_dir,
            self.audio_dir,
            self.uploads_dir,
            self.temp_dir,
            self.exports_dir,
        ]:
            directory.mkdir(parents=True, exist_ok=True)


settings = Settings()
