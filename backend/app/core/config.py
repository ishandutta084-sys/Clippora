from pathlib import Path
from typing import Optional
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Base directory resolved reliably to the backend root directory
BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    app_name: str = "Clippora"
    app_version: str = "0.1.0"
    debug: bool = True

    # Storage & Worker Abstraction Configuration (Phase 9.1)
    storage_backend: str = Field(
        default="local",
        validation_alias="STORAGE_BACKEND",
        description="Active storage backend provider ('local' in Phase 9.1)",
    )
    worker_mode: str = Field(
        default="local",
        validation_alias="WORKER_MODE",
        description="Active worker dispatch mode ('local' in Phase 9.1)",
    )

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
    cors_allowed_origins: list[str] = Field(
        default=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ],
        validation_alias="CORS_ALLOWED_ORIGINS",
        description="Allowed frontend origins for CORS in local development",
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
        default="veryfast",
        validation_alias="RENDERING_PRESET",
        description="Default FFmpeg encoding speed/compression preset",
    )
    rendering_crf: int = Field(
        default=23,
        ge=0,
        le=51,
        validation_alias="RENDERING_CRF",
        description="Default libx264 Constant Rate Factor (CRF) for rendered clips",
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

    # Vertical 9:16 Conversion Configuration (Phase 5, Task 5.3)
    vertical_output_width: int = Field(
        default=720,
        gt=0,
        validation_alias="VERTICAL_OUTPUT_WIDTH",
        description="Default output width in pixels for 9:16 vertical conversion (must be even)",
    )
    vertical_output_height: int = Field(
        default=1280,
        gt=0,
        validation_alias="VERTICAL_OUTPUT_HEIGHT",
        description="Default output height in pixels for 9:16 vertical conversion (must be even)",
    )
    vertical_default_mode: str = Field(
        default="fit",
        validation_alias="VERTICAL_DEFAULT_MODE",
        description="Default vertical conversion mode ('fit' or 'center_crop')",
    )
    vertical_fit_pad_color: str = Field(
        default="black",
        validation_alias="VERTICAL_FIT_PAD_COLOR",
        description="Background padding color for vertical fit mode (e.g. 'black', '#0A0A0A')",
    )
    vertical_duration_tolerance_seconds: float = Field(
        default=1.0,
        gt=0.0,
        validation_alias="VERTICAL_DURATION_TOLERANCE_SECONDS",
        description="Maximum allowed duration difference in seconds after vertical conversion",
    )

    # Smart Cropping & Subject Framing Configuration (Phase 5, Task 5.4)
    smart_crop_sample_interval_seconds: float = Field(
        default=0.5,
        gt=0.0,
        validation_alias="SMART_CROP_SAMPLE_INTERVAL_SECONDS",
        description="Interval in seconds between sampled frames for subject detection",
    )
    smart_crop_max_sampled_frames: int = Field(
        default=120,
        ge=1,
        validation_alias="SMART_CROP_MAX_SAMPLED_FRAMES",
        description="Maximum number of frames sampled per clip during smart crop analysis",
    )
    smart_crop_smoothing_alpha: float = Field(
        default=0.3,
        gt=0.0,
        le=1.0,
        validation_alias="SMART_CROP_SMOOTHING_ALPHA",
        description="Exponential moving average smoothing factor for crop window movement",
    )
    smart_crop_max_step_pixels: float = Field(
        default=40.0,
        ge=0.0,
        validation_alias="SMART_CROP_MAX_STEP_PIXELS",
        description="Maximum allowed crop window displacement in pixels per sample interval",
    )
    smart_crop_min_detection_ratio: float = Field(
        default=0.2,
        ge=0.0,
        le=1.0,
        validation_alias="SMART_CROP_MIN_DETECTION_RATIO",
        description="Minimum fraction of sampled frames requiring a subject detection before fallback",
    )

    # Subtitle Generation & Synchronization Configuration (Phase 5, Task 5.5)
    subtitle_default_format: str = Field(
        default="srt",
        validation_alias="SUBTITLE_DEFAULT_FORMAT",
        description="Default subtitle output format ('srt' or 'vtt')",
    )
    subtitle_max_chars_per_line: int = Field(
        default=38,
        ge=10,
        validation_alias="SUBTITLE_MAX_CHARS_PER_LINE",
        description="Maximum characters per subtitle line",
    )
    subtitle_max_lines_per_cue: int = Field(
        default=2,
        ge=1,
        le=4,
        validation_alias="SUBTITLE_MAX_LINES_PER_CUE",
        description="Maximum lines per subtitle cue",
    )
    subtitle_min_cue_duration_seconds: float = Field(
        default=0.4,
        gt=0.0,
        validation_alias="SUBTITLE_MIN_CUE_DURATION_SECONDS",
        description="Minimum duration in seconds for a subtitle cue",
    )
    subtitle_max_cue_duration_seconds: float = Field(
        default=5.0,
        gt=0.0,
        validation_alias="SUBTITLE_MAX_CUE_DURATION_SECONDS",
        description="Maximum duration in seconds for a single subtitle cue before splitting",
    )

    # Subtitle Styling & Burning Configuration (Phase 5, Task 5.6)
    subtitle_burn_default_preset: str = Field(
        default="classic",
        validation_alias="SUBTITLE_BURN_DEFAULT_PRESET",
        description="Default subtitle burning preset ('classic', 'bold_shorts', 'minimal', 'custom')",
    )
    subtitle_burn_font_family: str = Field(
        default="Arial",
        validation_alias="SUBTITLE_BURN_FONT_FAMILY",
        description="Default font family for burned-in subtitles",
    )
    subtitle_burn_margin_v: int = Field(
        default=140,
        ge=20,
        le=500,
        validation_alias="SUBTITLE_BURN_MARGIN_V",
        description="Default bottom safe-area vertical margin for 720x1280 burned subtitles",
    )
    subtitle_burn_margin_h: int = Field(
        default=48,
        ge=10,
        le=200,
        validation_alias="SUBTITLE_BURN_MARGIN_H",
        description="Default left/right horizontal safe-area margin for 720x1280 burned subtitles",
    )

    # Batch Rendering Worker Configuration (Phase 5, Task 5.7 & Phase 8.2E)
    rendering_worker_concurrency: int = Field(
        default=1,
        ge=1,
        le=2,
        validation_alias="RENDERING_WORKER_CONCURRENCY",
        description="Maximum concurrent local batch rendering worker threads (default: 1)",
    )
    rendering_clip_concurrency: int = Field(
        default=2,
        ge=1,
        le=4,
        validation_alias="RENDERING_CLIP_CONCURRENCY",
        description="Maximum concurrent clip FFmpeg processes across local rendering (default: 2)",
    )
    rendering_ffmpeg_threads: int = Field(
        default=4,
        ge=0,
        le=16,
        validation_alias="RENDERING_FFMPEG_THREADS",
        description="FFmpeg -threads limit per clip render worker (0 = auto, default: 4)",
    )
    rendering_max_queued_jobs: int = Field(
        default=5,
        ge=1,
        validation_alias="RENDERING_MAX_QUEUED_JOBS",
        description="Maximum number of active/queued batch rendering jobs allowed in local queue",
    )

    # AI Content Generation Configuration (Phase 6, Task 6.1)
    content_default_language: str = Field(
        default="en",
        validation_alias="CONTENT_DEFAULT_LANGUAGE",
        description="Default ISO language code for generated social media content",
    )
    content_supported_platforms: list[str] = Field(
        default=["instagram_reels", "youtube_shorts", "tiktok"],
        validation_alias="CONTENT_SUPPORTED_PLATFORMS",
        description="Supported target short-form social media platforms",
    )
    content_max_title_length: int = Field(
        default=100,
        ge=10,
        le=300,
        validation_alias="CONTENT_MAX_TITLE_LENGTH",
        description="Maximum character length for generated clip titles",
    )
    content_max_caption_length: int = Field(
        default=2200,
        ge=50,
        le=5000,
        validation_alias="CONTENT_MAX_CAPTION_LENGTH",
        description="Maximum character length for generated captions",
    )
    content_max_description_length: int = Field(
        default=5000,
        ge=50,
        le=10000,
        validation_alias="CONTENT_MAX_DESCRIPTION_LENGTH",
        description="Maximum character length for generated descriptions",
    )
    content_max_hashtag_count: int = Field(
        default=10,
        ge=1,
        le=30,
        validation_alias="CONTENT_MAX_HASHTAG_COUNT",
        description="Maximum number of hashtags generated per clip",
    )
    content_target_hashtag_count: int = Field(
        default=10,
        ge=1,
        le=30,
        validation_alias="CONTENT_TARGET_HASHTAG_COUNT",
        description="Target number of hashtags when sufficient keywords exist (8-12 recommended)",
    )
    content_default_generation_method: str = Field(
        default="deterministic_template",
        validation_alias="CONTENT_DEFAULT_GENERATION_METHOD",
        description="Default content generation strategy ('deterministic_template' or 'local_llm')",
    )

    # Platform-Specific Formatting Limits (Phase 6, Task 6.5)
    platform_instagram_max_caption_length: int = Field(
        default=2200,
        ge=50,
        validation_alias="PLATFORM_INSTAGRAM_MAX_CAPTION_LENGTH",
        description="Maximum caption length for Instagram Reels packages",
    )
    platform_instagram_max_hashtags: int = Field(
        default=10,
        ge=1,
        le=30,
        validation_alias="PLATFORM_INSTAGRAM_MAX_HASHTAGS",
        description="Maximum hashtags for Instagram Reels packages",
    )
    platform_youtube_max_title_length: int = Field(
        default=100,
        ge=10,
        validation_alias="PLATFORM_YOUTUBE_MAX_TITLE_LENGTH",
        description="Maximum title length for YouTube Shorts packages",
    )
    platform_youtube_max_description_length: int = Field(
        default=5000,
        ge=50,
        validation_alias="PLATFORM_YOUTUBE_MAX_DESCRIPTION_LENGTH",
        description="Maximum description length for YouTube Shorts packages",
    )
    platform_youtube_max_hashtags: int = Field(
        default=5,
        ge=1,
        le=30,
        validation_alias="PLATFORM_YOUTUBE_MAX_HASHTAGS",
        description="Maximum hashtags for YouTube Shorts packages",
    )
    platform_tiktok_max_caption_length: int = Field(
        default=2200,
        ge=50,
        validation_alias="PLATFORM_TIKTOK_MAX_CAPTION_LENGTH",
        description="Maximum caption length for TikTok packages",
    )
    platform_tiktok_max_hashtags: int = Field(
        default=8,
        ge=1,
        le=30,
        validation_alias="PLATFORM_TIKTOK_MAX_HASHTAGS",
        description="Maximum hashtags for TikTok packages",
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
        default="base",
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
    whisper_cpu_threads: int = Field(
        default=4,
        ge=0,
        le=32,
        validation_alias="WHISPER_CPU_THREADS",
        description="Number of CPU threads allocated to Faster-Whisper CTranslate2 (0 = library default)",
    )
    whisper_language: Optional[str] = Field(
        default=None,
        validation_alias="WHISPER_LANGUAGE",
        description="Spoken language code for transcription (None for automatic detection)",
    )
    whisper_beam_size: int = Field(
        default=1,
        validation_alias="WHISPER_BEAM_SIZE",
        description="Beam size for transcription decoding search",
    )
    whisper_best_of: int = Field(
        default=1,
        ge=1,
        validation_alias="WHISPER_BEST_OF",
        description="Number of candidates when sampling (best_of)",
    )
    whisper_vad_filter: bool = Field(
        default=True,
        validation_alias="WHISPER_VAD_FILTER",
        description="Enable Silero VAD speech filter to suppress non-speech intervals",
    )
    whisper_condition_on_previous_text: bool = Field(
        default=True,
        validation_alias="WHISPER_CONDITION_ON_PREVIOUS_TEXT",
        description="Condition decoding on previous segment text for continuity",
    )
    transcription_profile: str = Field(
        default="balanced",
        validation_alias="TRANSCRIPTION_PROFILE",
        description="Transcription engine profile ('fast', 'balanced', 'accurate', or 'custom')",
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
    transcription_chunk_duration_seconds: float = Field(
        default=300.0,
        gt=10.0,
        validation_alias="TRANSCRIPTION_CHUNK_DURATION_SECONDS",
        description="Target duration in seconds per audio chunk for long-video transcription (default: 300s / 5 min)",
    )
    transcription_chunk_overlap_seconds: float = Field(
        default=3.0,
        ge=0.0,
        le=30.0,
        validation_alias="TRANSCRIPTION_CHUNK_OVERLAP_SECONDS",
        description="Overlap in seconds between adjacent audio chunks to preserve boundary speech",
    )
    transcription_chunk_concurrency: int = Field(
        default=2,
        ge=1,
        le=4,
        validation_alias="TRANSCRIPTION_CHUNK_CONCURRENCY",
        description="Maximum concurrent chunk transcription workers on local CPU (default: 2)",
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

    @field_validator("storage_backend")
    @classmethod
    def _validate_storage_backend(cls, value: str) -> str:
        normalized = (value or "").strip().lower()
        supported = {"local"}
        if normalized not in supported:
            raise ValueError(
                f"Unsupported STORAGE_BACKEND='{value}'. Supported values: {sorted(supported)}."
            )
        return normalized

    @field_validator("worker_mode")
    @classmethod
    def _validate_worker_mode(cls, value: str) -> str:
        normalized = (value or "").strip().lower()
        supported = {"local"}
        if normalized not in supported:
            raise ValueError(
                f"Unsupported WORKER_MODE='{value}'. Supported values: {sorted(supported)}."
            )
        return normalized

    def validate_runtime_configuration(self) -> None:
        """Validate provider-independent runtime configuration at startup."""
        self._validate_storage_backend(self.storage_backend)
        self._validate_worker_mode(self.worker_mode)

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
    def subtitles_dir(self) -> Path:
        return self.storage_dir / "subtitles"

    @property
    def db_path(self) -> Path:
        return self.storage_dir / "clippora.db"

    # Direct uppercase property aliases
    @property
    def STORAGE_BACKEND(self) -> str:
        return self.storage_backend

    @property
    def WORKER_MODE(self) -> str:
        return self.worker_mode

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
            self.subtitles_dir,
        ]:
            directory.mkdir(parents=True, exist_ok=True)


settings = Settings()
