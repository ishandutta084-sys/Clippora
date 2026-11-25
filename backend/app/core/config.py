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

    # FFmpeg & Rendering Configuration (Phase 5)
    ffmpeg_path: Optional[Path] = Field(
        default=None,
        validation_alias="FFMPEG_PATH",
        description="Custom path to the ffmpeg executable (falls back to PATH lookup)",
    )
    ffprobe_path: Optional[Path] = Field(
        default=None,
        validation_alias="FFPROBE_PATH",
        description="Custom path to the ffprobe executable (falls back to PATH lookup)",
    )
    rendering_timeout_seconds: float = Field(
        default=60.0,
        gt=0.0,
        validation_alias="RENDERING_TIMEOUT_SECONDS",
        description="Default timeout in seconds for FFmpeg rendering operations",
    )
    rendering_video_codec: str = Field(
        default="libx264",
        validation_alias="RENDERING_VIDEO_CODEC",
        description="Default video codec for rendered clips",
    )
    rendering_audio_codec: str = Field(
        default="aac",
        validation_alias="RENDERING_AUDIO_CODEC",
        description="Default audio codec for rendered clips",
    )
    rendering_pixel_format: str = Field(
        default="yuv420p",
        validation_alias="RENDERING_PIXEL_FORMAT",
        description="Default pixel format for rendered clips",
    )
    rendering_preset: str = Field(
        default="medium",
        validation_alias="RENDERING_PRESET",
        description="Default FFmpeg encoding speed/compression preset",
    )
    rendering_container: str = Field(
        default="mp4",
        validation_alias="RENDERING_CONTAINER",
        description="Default container format extension for rendered clips",
    )
    clip_extraction_duration_tolerance_seconds: float = Field(
        default=1.0,
        gt=0.0,
        validation_alias="CLIP_EXTRACTION_DURATION_TOLERANCE_SECONDS",
        description="Maximum allowed difference in seconds between requested and extracted clip duration",
    )
    clip_extraction_min_free_disk_mb: int = Field(
        default=50,
        ge=0,
        validation_alias="CLIP_EXTRACTION_MIN_FREE_DISK_MB",
        description="Minimum free disk space in MB required before starting clip extraction",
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
    transcription_worker_concurrency: int = Field(
        default=1,
        ge=1,
        le=4,
        validation_alias="TRANSCRIPTION_WORKER_CONCURRENCY",
        description="Maximum concurrent local transcription worker threads (default: 1)",
    )
    transcription_max_queued_jobs: int = Field(
        default=10,
        ge=1,
        validation_alias="TRANSCRIPTION_MAX_QUEUED_JOBS",
        description="Maximum number of active/queued transcription jobs allowed in local queue",
    )

    # AI Moment Detection Configuration (Phase 4)
    moment_min_duration_seconds: float = Field(
        default=15.0,
        gt=0.0,
        validation_alias="MOMENT_MIN_DURATION_SECONDS",
        description="Minimum target clip duration in seconds for detected moments (default: 15.0)",
    )
    moment_max_duration_seconds: float = Field(
        default=30.0,
        gt=0.0,
        validation_alias="MOMENT_MAX_DURATION_SECONDS",
        description="Maximum target clip duration in seconds for detected moments (default: 30.0)",
    )
    moment_min_quality_score: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        validation_alias="MOMENT_MIN_QUALITY_SCORE",
        description="Minimum normalized quality threshold (0.0-1.0) for candidate moments",
    )
    moment_max_candidates_per_video: int = Field(
        default=10,
        ge=1,
        validation_alias="MOMENT_MAX_CANDIDATES_PER_VIDEO",
        description="Maximum number of candidate moments retained per video",
    )
    moment_context_window_seconds: float = Field(
        default=45.0,
        gt=0.0,
        validation_alias="MOMENT_CONTEXT_WINDOW_SECONDS",
        description="Target duration in seconds for grouped transcript context windows",
    )
    moment_context_overlap_segments: int = Field(
        default=1,
        ge=0,
        validation_alias="MOMENT_CONTEXT_OVERLAP_SEGMENTS",
        description="Number of overlapping segments retained between adjacent context windows",
    )

    # Moment Scoring Weights & Thresholds (Phase 4, Task 4.3)
    moment_weight_curiosity_hook: float = Field(default=25.0, ge=0.0, validation_alias="MOMENT_WEIGHT_CURIOSITY_HOOK")
    moment_weight_opinion_contrast: float = Field(default=20.0, ge=0.0, validation_alias="MOMENT_WEIGHT_OPINION_CONTRAST")
    moment_weight_storytelling: float = Field(default=15.0, ge=0.0, validation_alias="MOMENT_WEIGHT_STORYTELLING")
    moment_weight_emotional_surprise: float = Field(default=15.0, ge=0.0, validation_alias="MOMENT_WEIGHT_EMOTIONAL_SURPRISE")
    moment_weight_question_opening: float = Field(default=15.0, ge=0.0, validation_alias="MOMENT_WEIGHT_QUESTION_OPENING")
    moment_weight_payoff_ending: float = Field(default=10.0, ge=0.0, validation_alias="MOMENT_WEIGHT_PAYOFF_ENDING")
    moment_weight_transcript_reliability: float = Field(default=30.0, ge=0.0, validation_alias="MOMENT_WEIGHT_TRANSCRIPT_RELIABILITY")
    moment_weight_coherence: float = Field(default=25.0, ge=0.0, validation_alias="MOMENT_WEIGHT_COHERENCE")
    moment_weight_sentence_boundaries: float = Field(default=25.0, ge=0.0, validation_alias="MOMENT_WEIGHT_SENTENCE_BOUNDARIES")
    moment_weight_speech_density: float = Field(default=20.0, ge=0.0, validation_alias="MOMENT_WEIGHT_SPEECH_DENSITY")
    moment_category_min_confidence: int = Field(default=2, ge=1, validation_alias="MOMENT_CATEGORY_MIN_CONFIDENCE")
    moment_hook_min_score: float = Field(default=35.0, ge=0.0, le=100.0, validation_alias="MOMENT_HOOK_MIN_SCORE")
    moment_context_min_score: float = Field(default=40.0, ge=0.0, le=100.0, validation_alias="MOMENT_CONTEXT_MIN_SCORE")

    # Quality Filtering, Ranking & Clip Selection (Phase 4, Task 4.6)
    moment_selection_min_quality_score: float = Field(default=50.0, ge=0.0, le=100.0, validation_alias="MOMENT_SELECTION_MIN_QUALITY_SCORE")
    moment_allowed_clip_counts: list[int] = Field(default=[10, 30, 50, 100], validation_alias="MOMENT_ALLOWED_CLIP_COUNTS")
    moment_max_overlap_ratio: float = Field(default=0.5, ge=0.0, le=1.0, validation_alias="MOMENT_MAX_OVERLAP_RATIO")
    moment_rank_weight_engagement: float = Field(default=30.0, ge=0.0, validation_alias="MOMENT_RANK_WEIGHT_ENGAGEMENT")
    moment_rank_weight_quality: float = Field(default=30.0, ge=0.0, validation_alias="MOMENT_RANK_WEIGHT_QUALITY")
    moment_rank_weight_context: float = Field(default=15.0, ge=0.0, validation_alias="MOMENT_RANK_WEIGHT_CONTEXT")
    moment_rank_weight_hook: float = Field(default=15.0, ge=0.0, validation_alias="MOMENT_RANK_WEIGHT_HOOK")
    moment_rank_weight_boundary: float = Field(default=10.0, ge=0.0, validation_alias="MOMENT_RANK_WEIGHT_BOUNDARY")
    moment_diversity_penalty: float = Field(default=2.0, ge=0.0, le=20.0, validation_alias="MOMENT_DIVERSITY_PENALTY")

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
    def rendered_dir(self) -> Path:
        return self.storage_dir / "rendered"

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
            self.rendered_dir,
        ]:
            directory.mkdir(parents=True, exist_ok=True)


settings = Settings()
