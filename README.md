# Clippora

AI-powered video clipping platform that identifies engaging moments in long-form videos and converts them into short-form content.

## Vision

Clippora aims to automate finding interesting moments, generating short clips, adding subtitles, and preparing content for social media.

## Technology Stack

### Backend
- Python 3.12
- FastAPI
- Uvicorn
- Pydantic Settings

### Frontend
- React
- Vite
- TypeScript
- Tailwind CSS

### AI and Video Processing
- Faster-Whisper
- Ollama
- FFmpeg

## Running the Backend

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload
```

## Running Tests

All automated tests use isolated temporary storage environments and mocked external APIs:

```powershell
# Phase 6.7: Full end-to-end content generation verification
& "backend\.venv\Scripts\python.exe" backend\tests\test_e2e_content_generation.py

# Phase 6.6: Content generation API endpoints (generate, retrieve, update selection, delete)
& "backend\.venv\Scripts\python.exe" backend\tests\test_content_api.py

# Phase 6.5: Platform-specific content formatting (Instagram Reels, YouTube Shorts, TikTok)
& "backend\.venv\Scripts\python.exe" backend\tests\test_platform_formatting.py

# Phase 6.4: Hashtag generation engine (keyword extraction, grouping, normalization)
& "backend\.venv\Scripts\python.exe" backend\tests\test_hashtag_generation.py

# Phase 6.3: Caption & description generation (styles, short/standard, grounding)
& "backend\.venv\Scripts\python.exe" backend\tests\test_caption_description_generation.py

# Phase 6.2: Title & hook generation (spoken vs. editorial, styles, versioning)
& "backend\.venv\Scripts\python.exe" backend\tests\test_title_hook_generation.py

# Phase 6.1: AI content generation foundation (models, interfaces, versioning & grounding)
& "backend\.venv\Scripts\python.exe" backend\tests\test_content_generation_foundation.py

# Phase 5.8: Full end-to-end rendering pipeline verification (upload -> moments -> batch render -> FFprobe -> ZIP)
& "backend\.venv\Scripts\python.exe" backend\tests\test_e2e_rendering_pipeline.py

# Phase 5.7: Batch rendering queue, retry, cancellation & ZIP export
& "backend\.venv\Scripts\python.exe" backend\tests\test_batch_rendering.py

# Phase 5.6: Subtitle styling presets & FFmpeg burning
& "backend\.venv\Scripts\python.exe" backend\tests\test_subtitle_burning.py

# Phase 5.5: Subtitle generation & synchronization (SRT & WebVTT)
& "backend\.venv\Scripts\python.exe" backend\tests\test_subtitles.py

# Phase 5.4: Smart cropping, subject tracking, and center_crop fallback
& "backend\.venv\Scripts\python.exe" backend\tests\test_smart_crop.py

# Phase 5.3: Vertical 9:16 video conversion (fit & center_crop modes)
& "backend\.venv\Scripts\python.exe" backend\tests\test_vertical_conversion.py

# Phase 5.2: Timestamp-based clip extraction & FFprobe validation
& "backend\.venv\Scripts\python.exe" backend\tests\test_clip_extraction.py

# Phase 5.1: FFmpeg rendering foundation & subprocess security
& "backend\.venv\Scripts\python.exe" backend\tests\test_rendering_foundation.py

# Phase 4.7: Full end-to-end moment detection audit
& "backend\.venv\Scripts\python.exe" backend\tests\test_e2e_moment_detection.py

# Phase 4.6: Quality filtering, ranking, and requested clip selection
& "backend\.venv\Scripts\python.exe" backend\tests\test_clip_selection.py

# Phase 4.5: Clip start & end timestamp optimization
& "backend\.venv\Scripts\python.exe" backend\tests\test_boundary_optimization.py

# Phase 4.4: Context analysis and hook detection
& "backend\.venv\Scripts\python.exe" backend\tests\test_context_and_hooks.py

# Phase 4.3: Deterministic moment scoring engine
& "backend\.venv\Scripts\python.exe" backend\tests\test_moment_scoring.py

# Phase 4.2: Deterministic transcript-based candidate extraction
& "backend\.venv\Scripts\python.exe" backend\tests\test_candidate_extraction.py

# Phase 4.1: AI moment detection architecture & context windowing
& "backend\.venv\Scripts\python.exe" backend\tests\test_moment_detection_architecture.py

# Phase 3.7: Real end-to-end transcription pipeline audit (downloads small model if uncached)
& "backend\.venv\Scripts\python.exe" backend\tests\test_e2e_transcription_pipeline.py

# Background transcription jobs and worker lifecycle (mocked Faster-Whisper)
& "backend\.venv\Scripts\python.exe" backend\tests\test_transcription_jobs.py

# Transcription API endpoints (mocked Faster-Whisper, isolated DB/storage)
& "backend\.venv\Scripts\python.exe" backend\tests\test_transcription_api.py

# Transcript formatting and SQLite persistence
& "backend\.venv\Scripts\python.exe" backend\tests\test_transcript_persistence.py

# Faster-Whisper transcription service (mocked, no model download)
& "backend\.venv\Scripts\python.exe" backend\tests\test_transcription_service.py

# FFmpeg audio extraction service
& "backend\.venv\Scripts\python.exe" backend\tests\test_audio_extraction.py

# Faster-Whisper transcription foundation
& "backend\.venv\Scripts\python.exe" backend\tests\test_transcription_setup.py

# End-to-end ingestion lifecycle, failure scenarios, and pagination
& "backend\.venv\Scripts\python.exe" backend\tests\test_e2e_ingestion.py

# YouTube ingestion and security validation
& "backend\.venv\Scripts\python.exe" backend\tests\test_youtube.py

# Video library, search, filtering, and cascade deletion
& "backend\.venv\Scripts\python.exe" backend\tests\test_library.py

# FFmpeg thumbnail generation
& "backend\.venv\Scripts\python.exe" backend\tests\test_thumbnails.py

# FFprobe metadata extraction
& "backend\.venv\Scripts\python.exe" backend\tests\test_metadata.py

# Direct MP4 upload and container validation
& "backend\.venv\Scripts\python.exe" backend\tests\test_upload.py
```

## API Endpoints

- `GET /health` — Application health check
- `POST /api/videos/upload` — Multipart MP4 video upload (signature & MIME validated)
- `POST /api/videos/youtube` — YouTube video URL ingestion (`confirm_rights: true` required)
- `GET /api/videos` — Video library listing with search, filtering, and pagination
- `GET /api/videos/{video_id}` — Detailed video record and technical metadata
- `GET /api/videos/{video_id}/thumbnail` — Representative video thumbnail image
- `DELETE /api/videos/{video_id}` — Safe cascade deletion of video, thumbnail, and database record
- `GET /api/videos/storage/summary` — Storage statistics and disk consumption metrics
- `POST /api/videos/{video_id}/transcribe` — Queue a background transcription job (`202 Accepted`) or return an existing active job
- `GET /api/jobs/{job_id}` — Poll transcription job status, stage, progress, and timestamps
- `POST /api/jobs/{job_id}/cancel` — Cancel a queued transcription job (`409` if already running/finished)
- `GET /api/videos/{video_id}/transcript` — Retrieve saved transcript metadata, full text, and timestamped segments
- `DELETE /api/videos/{video_id}/transcript` — Delete saved transcript and segments without deleting the video

- `POST /api/render/batches` — Queue a batch rendering job (`202 Accepted`) for selected candidates
- `GET /api/render/batches/{job_id}` — Poll batch rendering status, clip counts, and progress percentage
- `GET /api/render/batches/{job_id}/items` — List individual clip statuses and output metadata
- `POST /api/render/batches/{job_id}/cancel` — Cancel a queued batch rendering job (`409` if running/finished)
- `POST /api/render/batches/{job_id}/retry` — Retry only failed clips in a `failed` or `partially_completed` batch (`202 Accepted`)
- `POST /api/render/batches/{job_id}/export` — Prepare a streaming ZIP archive with `manifest.json` for completed clips
- `GET /api/render/batches/{job_id}/export/download` — Download the prepared batch ZIP archive
- `POST /api/clips/{clip_id}/content/generate` — Generate grounded titles, hooks, captions, descriptions, hashtags, and platform packages (`201 Created`)
- `GET /api/clips/{clip_id}/content` — List saved content versions for a clip (optional `platform` and `version` filters)
- `GET /api/content/{content_id}` — Retrieve a single content record with variations and platform packages
- `PATCH /api/content/{content_id}/selection` — Update preferred title/hook/caption/description from existing variations and re-format platform package
- `DELETE /api/content/{content_id}` — Delete one content version without affecting clips, videos, or transcripts

## API Documentation

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

## Transcription Service & Configuration (Task 3.3)

- **Architecture**: `backend/app/services/transcription_service.py` (`transcribe_audio_file`) validates extracted WAV inputs inside `backend/storage/audio/` via `verify_audio_file()`, lazily loads and reuses the thread-safe singleton `WhisperModelManager` (`backend/app/services/transcription/model_manager.py`), streams segments from Faster-Whisper's generator on disk without loading the WAV into memory, and returns structured `TranscriptionResult` (`TranscriptMetadata` + `TranscriptSegment` list). Designed as a synchronous service function ready for thread-pool / worker execution.
- **CPU INT8 Settings**: Configured for CPU-only inference on Intel i5 13th Gen without GPU/CUDA requirements:
  - `WHISPER_MODEL_SIZE`: Whisper model size (default: `small`; options: `tiny`, `base`, `small`, `medium`, `large-v3`)
  - `WHISPER_DEVICE`: Inference device (default: `cpu`)
  - `WHISPER_COMPUTE_TYPE`: Precision (default: `int8` for quantized CPU execution)
  - `WHISPER_LANGUAGE`: Language code (default: `None` for automatic language detection; supports explicit ISO-639-1 override)
  - `WHISPER_BEAM_SIZE`: Beam search width (default: `5`)
  - `WHISPER_VAD_FILTER`: Silero VAD speech filter (default: `true`)
- **Model Download & Lifecycle**: Models are not downloaded or loaded at application startup. On the first transcription request, `WhisperModelManager` downloads (if not cached in `backend/storage/models/`) and initializes the model once under a thread lock, reusing the single instance across requests.
- **Resource Considerations**: Keeps a single `small` `int8` model resident in RAM (~500 MB) and streams WAV audio from disk; synchronous inference should be offloaded from the FastAPI event loop (e.g., `asyncio.to_thread` or a worker queue) when wired to endpoints.

## Audio Extraction Service (Task 3.2)

- **Architecture**: `backend/app/services/audio_service.py` (`extract_audio_from_video`, `verify_audio_file`) validates that source videos exist inside `backend/storage/videos/`, inspects audio streams via FFprobe, executes FFmpeg directly on disk with `shell=False` and atomic temporary writes, and verifies the resulting file with FFprobe.
- **Output Format**: WAV (`pcm_s16le`), mono (`1` channel), `16,000 Hz` sample rate.
- **Storage Location**: `backend/storage/audio/` with deterministic hash-suffixed filenames (`<stem>_<hash>.wav`), avoiding duplicate extraction and never overwriting existing audio or original video files.
- **Configuration**: `FFMPEG_AUDIO_TIMEOUT_SECONDS` (default: `60.0` seconds) in `backend/app/core/config.py` / `backend/.env.example`.
- **Known Limitations**: Source videos must reside within `STORAGE_DIR/videos`; videos without an audio stream are rejected; requires `ffmpeg` and `ffprobe` on `PATH`.

## Transcript Formatting & Database Persistence (Task 3.4)

- **Formatter**: `backend/app/services/transcript_formatter.py` (`format_and_validate_transcript`) validates metadata and segment timestamps (`start_time >= 0`, `end_time > start_time`, chronological ordering), normalizes numeric types, preserves original recognized text and timestamps, joins segment text into `full_text`, and handles empty transcripts without inventing speech.
- **Database Schema (`backend/app/db/database.py`)**:
  - `transcripts`: `id` (PK), `video_id` (`UNIQUE` FK -> `videos(id)` `ON DELETE CASCADE`), `language`, `language_probability`, `audio_duration`, `processing_duration`, `full_text`, `status`, `created_at`, `updated_at`.
  - `transcript_segments`: `id` (PK), `transcript_id` (FK -> `transcripts(id)` `ON DELETE CASCADE`), `segment_index`, `start_time` (`REAL >= 0`), `end_time` (`REAL > start_time`), `text`, `avg_log_probability`, `no_speech_probability`, `UNIQUE(transcript_id, segment_index)`.
- **Re-Transcription & Migration**: `save_transcript()` runs inside a single transaction with `PRAGMA foreign_keys = ON`, updating/replacing the existing transcript and segments for a `video_id` without creating duplicates or partial writes. `init_db()` creates the new tables and indexes idempotently without modifying existing Phase 2 `videos` rows.

## Transcription API & Background Jobs (Tasks 3.5–3.6)

- **Job Lifecycle**: `POST /api/videos/{video_id}/transcribe` validates the video and optional `{"language": "..."}` override, creates (or reuses an active) `queued` job in `transcription_jobs`, submits it to `TranscriptionWorker`, and returns `202 Accepted` with `status_url` (`/api/jobs/{job_id}`).
- **Stages & Honest Progress**: `queued` (0%) → `extracting_audio` (10%) → `transcribing` (40%) → `saving_transcript` (85%) → `completed` (100%), or `failed` / `cancelled`.
- **Example `202 Accepted` Response**: `{"job_id": "...", "video_id": "...", "status": "queued", "progress": 0, "current_stage": "queued", "status_url": "/api/jobs/..."}`
- **Worker Configuration & Concurrency**: `TRANSCRIPTION_WORKER_CONCURRENCY` (default `1`, max `4`) and `TRANSCRIPTION_MAX_QUEUED_JOBS` (default `10`) bound memory usage on 16GB RAM systems and prevent simultaneous Whisper model initialization.
- **Cancellation & Crash Limitations**: `POST /api/jobs/{job_id}/cancel` cancels `queued` jobs before execution while preserving any previously saved transcript; running (`processing`) jobs cannot be force-killed safely and return `409 Conflict`. This local in-process `ThreadPoolExecutor` queue is not durable across unexpected process crashes or restarts.
- **`GET /api/videos/{video_id}/transcript` & `DELETE /api/videos/{video_id}/transcript`**: Retrieve or delete saved transcripts (`ON DELETE CASCADE` to segments) without deleting the original video.

## AI Moment Detection Architecture (Phase 4, Task 4.1)

- **Modular Package (`backend/app/services/moment_detection/`)**:
  - `models.py`: `MomentCategory` enum (`storytelling`, `educational`, `funny`, `emotional`, `controversial`, `surprising`, `motivational`, `opinion`, `unknown`), `TranscriptContextSegment`, `TranscriptContextWindow`, and `MomentCandidate` with strict finite timestamp, duration, and score validation.
  - `context_preparer.py`: `prepare_transcript_context_windows()` and `build_context_windows_from_segments()` read saved transcripts in chronological order, preserve original timestamps and text, avoid unnecessary sentence splits, and retain surrounding context.
  - `interfaces.py`: Protocol contracts for `CandidateExtractor`, `CandidateScorer`, `HookAnalyzer`, `BoundarySelector`, `QualityFilterAndRanker`, and `MomentSelector`.
  - `candidate_extractor.py`: `TranscriptCandidateExtractor`, `extract_candidates_from_video()`, and `extract_candidates_from_segments()` deterministically group chronological segments into 15–30s candidate windows (`MOMENT_MIN_DURATION_SECONDS`..`MOMENT_MAX_DURATION_SECONDS`), preferring sentence-ending boundaries while preserving exact timestamps and text without fabricating categories, hooks, or scores.
- **Scoring Engine (`backend/app/services/moment_scoring_service.py`, Task 4.3)**:
  - `score_candidate()` / `DeterministicMomentScorer` computes normalized `0–100` `engagement_score` (weighted sum of `curiosity_hook`, `opinion_contrast`, `storytelling`, `emotional_surprise`, `question_opening`, `payoff_ending`), normalized `0–100` `quality_score` (weighted sum of `transcript_reliability`, `coherence`, `sentence_boundaries`, `speech_density`), and conservative `MomentCategory` classification (`MOMENT_CATEGORY_MIN_CONFIDENCE=2`, falling back to `unknown` on weak or tied signals). These are deterministic heuristic ranking signals, not virality predictions.
- **Context & Hook Detection (`backend/app/services/context_hook_service.py`, Task 4.4)**:
  - `analyze_candidate_context_and_hook()` / `DeterministicHookAnalyzer` evaluates standalone context completeness (`context_score` 0–100, `starts_mid_sentence`, `has_complete_thought`, `has_clear_ending`, `missing_context_indicators`) and extracts verbatim opening hooks (`hook_text`, `hook_type`, `hook_score` 0–100) only when meeting `MOMENT_HOOK_MIN_SCORE` (`35.0`), without rewriting words or altering existing scores/timestamps.
- **Timestamp Optimization (`backend/app/services/boundary_optimization_service.py`, Task 4.5)**:
  - `optimize_candidate_boundaries()` / `DeterministicBoundarySelector` refines start/end boundaries using only actual segment timestamps (never inventing word-level timings), preferring clean sentence boundaries, hook preservation, and `MOMENT_MIN_DURATION_SECONDS`..`MOMENT_MAX_DURATION_SECONDS` (`15–30s`) within `video_duration`, updating `transcript_text` when boundaries change and recording `boundary_optimization` metadata.
- **Quality Filtering & Clip Selection (`backend/app/services/clip_selection_service.py`, Task 4.6)**:
  - `select_final_clips()` / `DeterministicClipSelector` enforces eligibility (valid timestamps, `15–30s` duration, non-empty text, `is_suitable`, `MOMENT_SELECTION_MIN_QUALITY_SCORE=50.0`, `MOMENT_CONTEXT_MIN_SCORE=40.0`), computes normalized `0–100` `ranking_score` (`engagement=30`, `quality=30`, `context=15`, `hook=15`, `boundary=10`), removes exact duplicates and high-overlap clips (`MOMENT_MAX_OVERLAP_RATIO=0.5`), applies a gentle diversity tie-breaker (`MOMENT_DIVERSITY_PENALTY=2.0`), and selects up to `10`, `30`, `50`, or `100` clips without fabricating artificial clips.
- **Configuration**: `MOMENT_MIN_DURATION_SECONDS` (`15.0`), `MOMENT_MAX_DURATION_SECONDS` (`30.0`), `MOMENT_MIN_QUALITY_SCORE` (`0.5`), `MOMENT_MAX_CANDIDATES_PER_VIDEO` (`10`), `MOMENT_CONTEXT_WINDOW_SECONDS` (`45.0`), and `MOMENT_CONTEXT_OVERLAP_SEGMENTS` (`1`).

## Development Status

Phase 1 (Foundation & Architecture), Phase 2 (Video Ingestion & Local Storage), Phase 3 (AI Transcription & Background Jobs), and Phase 4 (AI Moment Detection & Video Processing) are complete and verified.
Phase 1–6 (Foundation, Ingestion, Transcription, Moment Detection, Video Rendering & Export, and AI Content Generation) are complete and verified.

## FFmpeg Rendering Foundation (Phase 5, Task 5.1)

- **Architecture (`backend/app/services/rendering_service.py`)**:
  - `resolve_ffmpeg_path()` and `resolve_ffprobe_path()`: Resolve executable paths prioritizing configured `settings.ffmpeg_path` / `settings.ffprobe_path` with graceful fallback to system `PATH`.
  - `get_ffmpeg_version()` and `get_ffprobe_version()`: Run `-version` and extract clean version strings using regex matching across release builds and git snapshots.
  - `validate_rendering_environment()`: Performs complete health check returning structured dictionary with binary paths, versions, storage paths, and availability status.
  - `execute_ffmpeg_command()`: Secure subprocess execution wrapper using argument lists (`shell=False`, null byte checks), timeout handling, atomic temporary writes (`.tmp_<uuid>_<output_name>` atomically renamed on returncode 0), automatic unlinking of partial files on failure/timeout, stderr path sanitization (`sanitize_rendering_error`), and path traversal prevention.
  - Master Video Protection: Enforces that rendered outputs reside inside `settings.storage_dir`, strictly rejects outputs targeting `settings.videos_dir`, rejects collision with any source input video, and prevents accidental file overwrites when `overwrite=False`.
  - Storage & Utilities: `generate_rendered_filename()` generates collision-resistant UUID-based filenames in `backend/storage/rendered/`; `cleanup_rendered_file()` safely unlinks clips inside storage; and `cleanup_stranded_temporary_artifacts()` purges orphaned `.tmp_*` files older than a configurable threshold.
- **Rendering Configuration (`backend/app/core/config.py`)**:
  - `FFMPEG_PATH`: Optional custom absolute path to `ffmpeg` binary.
  - `FFPROBE_PATH`: Optional custom absolute path to `ffprobe` binary.
  - `RENDERING_TIMEOUT_SECONDS`: Default execution timeout in seconds (`60.0`).
  - `RENDERING_VIDEO_CODEC`: Default video codec (`libx264`).
  - `RENDERING_AUDIO_CODEC`: Default audio codec (`aac`).
  - `RENDERING_PIXEL_FORMAT`: Default pixel format (`yuv420p`).
  - `RENDERING_PRESET`: Default compression/speed preset (`medium`).
  - `RENDERING_CONTAINER`: Default container format (`mp4`).
  - Dedicated storage directory: `backend/storage/rendered/` initialized via `settings.init_storage()`.

## Timestamp-Based Clip Extraction (Phase 5, Task 5.2)

- **Service (`backend/app/services/clip_extraction_service.py`)**:
  - `extract_clip(video_id, candidate_id, start_time, end_time)` and `extract_clip_for_candidate(candidate)` validate candidate IDs, finite/non-negative/ordered timestamps, source video existence in SQLite and `backend/storage/videos/`, duration bounds, and minimum free disk space (`CLIP_EXTRACTION_MIN_FREE_DISK_MB=50`) before rendering into `backend/storage/rendered/` using UUID-based filenames.
- **FFmpeg Seeking Strategy & Accuracy Trade-off**:
  - Places `-ss <start_time>` before `-i` (input seeking) combined with `-t <duration>`, frame-accurate re-encoding (`libx264` + `aac` or `-an` for silent sources), `-af aresample=async=1:first_pts=0`, `-avoid_negative_ts make_zero`, and `-movflags +faststart`.
  - *Trade-off*: Stream copying (`-c copy`) is faster but snaps to keyframes (often drifting 2–10s and risking A/V desync). Re-encoding is slower on CPU, but guarantees frame-accurate cuts, A/V synchronization, and immediate MP4 playability.
  - *Accuracy Limitations*: Output duration is validated against `CLIP_EXTRACTION_DURATION_TOLERANCE_SECONDS` (default `1.0s`) to account for frame-rate quantization and AAC audio frame padding.
- **Output Validation & Database Persistence**:
  - `validate_extracted_clip()` uses FFprobe (`extract_video_metadata`) to confirm non-zero size, valid MP4 container, video stream, matching audio presence, and duration within tolerance. Failed validations delete incomplete files and mark the `clips` row `FAILED`.
  - `clips` SQLite table (`backend/app/db/database.py`) tracks `id`, `video_id` (`ON DELETE CASCADE`), `candidate_id`, `start_time`, `end_time`, `requested_duration`, `actual_duration`, `stored_filename`, `file_size`, `status`, `error_message`, `created_at`, and `updated_at`.

## Vertical 9:16 Video Conversion (Phase 5, Task 5.3)

- **Service (`backend/app/services/vertical_conversion_service.py`)**:
  - `convert_clip_to_vertical(clip_id, *, mode=None, width=None, height=None, pad_color=None)` resolves an existing extracted clip from `clips` inside `backend/storage/rendered/`, validates even 9:16 dimensions (default `720x1280`, `libx264`, `aac`, `yuv420p`, `medium` preset, MP4), and writes a separate UUID-named MP4 without modifying the original extracted clip.
- **Conversion Modes & FFmpeg Filter Strategy**:
  - `fit` (`VerticalConversionMode.FIT`): `scale=w=720:h=1280:force_original_aspect_ratio=decrease:flags=lanczos,pad=w=720:h=1280:x=(ow-iw)/2:y=(oh-ih)/2:color=black,setsar=1,format=yuv420p` — preserves the entire source frame proportionally with neutral/black padding (`VERTICAL_FIT_PAD_COLOR`).
  - `center_crop` (`VerticalConversionMode.CENTER_CROP`): `scale=w=720:h=1280:force_original_aspect_ratio=increase:flags=lanczos,crop=w=720:h=1280:x=(iw-ow)/2:y=(ih-oh)/2,setsar=1,format=yuv420p` — fills `720x1280` proportionally and crops excess horizontal/vertical edges from the center.
  - Rotation metadata is decoded upright automatically by FFmpeg (`-autorotate`) before filtering and stripped from the re-encoded output.
- **Audio Handling, Validation & Database Persistence**:
  - Preserves synchronized AAC audio (`-af aresample=async=1:first_pts=0`) when present and cleanly handles silent clips (`-an`).
  - `validate_vertical_output()` verifies exact `720x1280` dimensions, 9:16 DAR, `yuv420p`, MP4 container, audio parity, and duration tolerance (`VERTICAL_DURATION_TOLERANCE_SECONDS=1.0`), deleting failed outputs while keeping the source clip intact.
  - `clip_variants` SQLite table (`backend/app/db/database.py`) stores `id`, `source_clip_id` (`ON DELETE CASCADE`), `video_id`, `conversion_mode`, `output_filename`, `width`, `height`, `file_size`, `duration_seconds`, `status`, `error_message`, `created_at`, and `updated_at`.
- **Known Limitations**: Uses static centered framing (`fit` and `center_crop`); face detection and smart speaker tracking are scheduled for Task 5.4.

## Smart Cropping & Subject Framing (Phase 5, Task 5.4)

- **Service (`backend/app/services/smart_crop_service.py`)**:
  - `analyze_clip_for_smart_crop()` samples frames sequentially using PyAV (`av==16.1.0`) at `SMART_CROP_SAMPLE_INTERVAL_SECONDS` (`0.5s`) up to `SMART_CROP_MAX_SAMPLED_FRAMES` (`120`) without loading the full video into RAM, releasing each frame buffer immediately after detection.
  - **Detection Approach & Dependencies**: Uses a pluggable `SubjectDetector` protocol with `OpenCVHaarSubjectDetector` (`haarcascade_frontalface_default.xml`) when optional `opencv-python` / `opencv-python-headless` is installed. No large AI models or external weights are downloaded.
  - **Crop Tracking & Smoothing**: `select_primary_subject()` balances bounding-box area and temporal proximity across multiple subjects; `clamp_crop_origin()` keeps the crop window strictly within source dimensions; and `smooth_and_interpolate_keyframes()` interpolates detection gaps and applies Exponential Moving Average (`SMART_CROP_SMOOTHING_ALPHA=0.3`) + per-sample step clamping (`SMART_CROP_MAX_STEP_PIXELS=40.0`) to prevent sudden jumps.
  - **FFmpeg Integration**: `build_smart_crop_filter_graph()` compiles smoothed keyframes into a piecewise-linear `crop=w=...:h=...:x='...':y='...'` expression followed by `scale=w=720:h=1280:flags=lanczos,setsar=1,format=yuv420p` in a single pass with zero intermediate video files.
  - **Explicit Fallback Behavior**: If OpenCV is unavailable or fewer than `SMART_CROP_MIN_DETECTION_RATIO` (`0.2`) sampled frames contain detections, `convert_clip_to_vertical(..., mode="smart_crop")` explicitly falls back to `center_crop` and records `requested_mode='smart_crop'`, `actual_mode='center_crop'`, `fallback_occurred=True`, and `fallback_reason` in `clip_variants`.
- **CPU & Memory Limitations**: Sequential PyAV decoding + optional Haar cascade runs on CPU in ~50–150 MB RAM; if `cv2` is not installed in `.venv`, `smart_crop` deterministically falls back to `center_crop`.

## Subtitle Generation & Synchronization (Phase 5, Task 5.5)

- **Service (`backend/app/services/subtitle_service.py`)**:
  - `generate_subtitles_for_clip(clip_id, *, subtitle_format=None, ...)` reuses saved Faster-Whisper transcript segments (`get_transcript_with_segments`) without re-transcribing or modifying original transcripts/videos.
  - **Supported Formats**: `srt` (`HH:MM:SS,mmm`) and `vtt` (`WEBVTT`, `HH:MM:SS.mmm`) written in UTF-8 (preserving Unicode/multilingual text and emojis).
  - **Timestamp Conversion**: Overlapping segments are converted to clip-relative time via `relative_start = max(segment_start, clip_start) - clip_start` and `relative_end = min(segment_end, clip_end) - clip_start`, clamped to `[0, clip_duration]`, sorted chronologically, and zero/invalid cues rejected.
  - **Text Splitting & Timing Limitation**: Wraps lines up to `SUBTITLE_MAX_CHARS_PER_LINE` (`38`) and `SUBTITLE_MAX_LINES_PER_CUE` (`2`) without splitting words mid-word, preferring natural punctuation/word boundaries. When long segments are split into multiple cues (`SUBTITLE_MAX_CUE_DURATION_SECONDS=5.0`, `SUBTITLE_MIN_CUE_DURATION_SECONDS=0.4`), the segment's interval is distributed proportionally by character count (since only segment-level timestamps are stored, split timing is an approximation rather than word-level alignment).
  - **Storage & Persistence**: Saved under `backend/storage/subtitles/` with UUID filenames (`sub_<clip_id>_<uuid>.<ext>`) and tracked in the `subtitles` SQLite table (`id`, `clip_id` `ON DELETE CASCADE`, `transcript_id`, `subtitle_format`, `stored_filename`, `cue_count`, `file_size`, `status`, `error_message`, `created_at`, `updated_at`).

## Subtitle Styling & Burning (Phase 5, Task 5.6)

- **Service (`backend/app/services/subtitle_burning_service.py`)**:
  - `burn_subtitles_into_clip(clip_id, *, preset=None, custom_style=None, variant_id=None, subtitle_id=None)` permanently embeds synchronized SRT/WebVTT subtitles into a separate MP4 using FFmpeg's `subtitles` (`libass`) filter (`charenc=UTF-8`, `original_size=720x1280`, `force_style=...`) without modifying source clips or subtitle files.
- **Presets & Customization (`SubtitleStylePreset`, `SubtitleStyleConfig`)**:
  - `classic`: White text (`#FFFFFF`), semi-transparent dark background box (`0.55` opacity, `BorderStyle=3`), `Arial`, `FontSize=42`, center-aligned (`Alignment=2`), bottom safe-area margin (`MarginV=140`, `MarginL=48`, `MarginR=48`).
  - `bold_shorts`: Bold white text (`FontSize=50`, `Bold=-1`), thick dark outline (`Outline=4`, `BorderStyle=1`), center-aligned, `MarginV=150`.
  - `minimal`: Clean white text (`FontSize=38`), subtle dark background (`0.35` opacity), `Outline=1`, `MarginV=130`.
  - `custom`: Configurable `font_family`, `font_size`, `bold`, `text_color`, `outline_color`, `outline_thickness`, `background_color`, `background_opacity`, `margin_v`, `margin_l`, `margin_r`, and `max_line_width`.
- **FFmpeg Filter, Fonts & Windows Compatibility**:
  - Verifies `subtitles` (`libass`) filter availability (`is_subtitles_filter_available()`) and local font availability (`validate_font_availability()` checking `C:\Windows\Fonts` on Windows) without downloading external fonts.
  - Escapes Windows drive colons, backslashes, quotes, and brackets via `escape_ffmpeg_filter_path()` (`C:\...` → `C\:/...`) and executes with `shell=False` via Task 5.1 `execute_ffmpeg_command()`.
  - Persists results in the `burned_clips` SQLite table (`ON DELETE CASCADE` to `clips` and `subtitles`).

## Batch Rendering & Export Management (Phase 5, Task 5.7)

- **Worker & Concurrency (`backend/app/services/batch_rendering_service.py`)**:
  - `RenderingWorker` uses a bounded `ThreadPoolExecutor` (`RENDERING_WORKER_CONCURRENCY=1`, `RENDERING_MAX_QUEUED_JOBS=5`) managed by FastAPI `lifespan`, processing selected candidates sequentially per batch: `extracting_clip` → `converting_vertical` (with `smart_crop` fallback if selected) → `generating_subtitles` → `burning_subtitles`.
  - **Progress & Partial Failure**: Derives `progress_percentage` directly from `(completed_clips + failed_clips) / total_clips * 100`. Individual clip failures are isolated and recorded so remaining valid clips still complete (`partially_completed`).
  - **Cancellation & Retry**: `queued` jobs can be cancelled (`POST /api/render/batches/{job_id}/cancel`); running FFmpeg jobs cannot be force-killed safely (`409 Conflict`). `POST /api/render/batches/{job_id}/retry` re-queues only `failed` items without duplicating already `completed` clips.
  - **ZIP Export**: `prepare_batch_export_zip()` streams completed MP4s from `backend/storage/rendered/` into a unique ZIP in `backend/storage/exports/` via `.tmp_*` atomic writes, embedding `manifest.json` and excluding failed/temporary/source files.
- **Known Limitations**: In-process `ThreadPoolExecutor` queue is not durable across unexpected process crashes; running FFmpeg subprocesses cannot be mid-frame cancelled.

## AI Content Generation Foundation (Phase 6, Task 6.1)

- **Modular Package (`backend/app/services/content_generation/`)**:
  - `models.py`: `TargetPlatform` (`instagram_reels`, `youtube_shorts`, `tiktok`), `GenerationMethod` (`deterministic_template`, `local_llm`), `ContentGenerationStatus`, `ContentGenerationInput`, `GeneratedContentDraft`, `ClipContentRecord`, and grounding exceptions.
  - `interfaces.py`: Provider-independent Protocols for `ContentGenerationProvider`, `PlatformFormatter`, `HashtagGenerator`, `ContentValidator`, and `ContentRepository`.
  - `deterministic_provider.py`: `prepare_content_generation_input()` (grounding from saved transcript & clip metadata), `DeterministicTemplateContentProvider`, `BasicContentValidator` (enforcing length limits and verbatim spoken-hook checks), and `SQLiteContentRepository`.
- **Database Model (`clip_contents` in `backend/app/db/database.py`)**:
  - Stores versioned content records (`version_number` auto-incremented per `(clip_id, target_platform)`) with `ON DELETE CASCADE` to `videos` and `clips`, `is_hook_spoken` flag, and JSON `hashtags`.
- **Configuration**: `CONTENT_DEFAULT_LANGUAGE=en`, `CONTENT_SUPPORTED_PLATFORMS`, `CONTENT_MAX_TITLE_LENGTH=100`, `CONTENT_MAX_CAPTION_LENGTH=2200`, `CONTENT_MAX_DESCRIPTION_LENGTH=5000`, `CONTENT_MAX_HASHTAG_COUNT=10`, and `CONTENT_DEFAULT_GENERATION_METHOD=deterministic_template`.
- **Known Limitations**: Foundation only; API endpoints, platform-specific copywriting optimization, and optional local LLM (Ollama) provider are scheduled for subsequent Phase 6 tasks.

## Title & Hook Generation (Phase 6, Task 6.2)

- **Service (`backend/app/services/content_generation/title_hook_service.py`)**:
  - `generate_titles_and_hooks_for_clip(clip_id, ...)` generates up to 3 grounded `TitleVariation`s (`question`, `curiosity`, `educational`, `storytelling`, `bold_statement`, returning fewer when the transcript does not support multiple styles) within `CONTENT_MAX_TITLE_LENGTH` (`100`).
  - Generates up to 3 `HookVariation`s strictly separating **Spoken Hooks** (`HookOriginType.SPOKEN`, `is_spoken=True`, exact verbatim transcript excerpt with `source_start_time` / `source_end_time`) from **Editorial Hooks** (`HookOriginType.EDITORIAL`, `is_ai_generated=True`, labeled `"AI-generated editorial hook (not spoken)"`).
  - `validate_titles_and_hooks()` rejects empty values, length overflows, duplicates, invalid timestamps, non-verbatim spoken hooks, and detectable clickbait claims, and persists versioned records in `clip_contents` (`title_style`, `title_variations`, `hook_type`, `hook_source_start`, `hook_source_end`, `hook_variations`).
- **Validation Limitations**: Simple deterministic rules cannot perfectly detect all semantic unsupported claims. Caption, description, and hashtag generation are deferred to Task 6.3+.

## Caption & Description Generation (Phase 6, Task 6.3)

- **Service (`backend/app/services/content_generation/caption_description_service.py`)**:
  - `generate_captions_and_descriptions_for_clip(clip_id, ...)` generates up to 3 grounded `CaptionVariation`s across 5 styles (`engaging_conversational`, `informative_educational`, `storytelling`, `thought_provoking`, `minimal_direct`) within `CONTENT_MAX_CAPTION_LENGTH` (`2200`), avoiding title repetition, hashtags, and engagement bait.
  - Generates `standard` and `short` (`<= 160` chars) `DescriptionVariation`s summarizing the clip's transcript and duration within `CONTENT_MAX_DESCRIPTION_LENGTH` (`5000`).
  - `validate_captions_and_descriptions()` rejects empty outputs, length overflows, duplicates, embedded `#` hashtags, fabricated quotes not in the transcript, and detectable unsupported claims, persisting new versions in `clip_contents` (`caption_style`, `caption_variations`, `description_style`, `description_variations`) without overwriting earlier title/hook versions.
- **Limitations**: Deterministic templates prioritize factual grounding over human-level creative copywriting; hashtag generation is deferred to Task 6.4+.

## Hashtag Generation Engine (Phase 6, Task 6.4)

- **Service (`backend/app/services/content_generation/hashtag_service.py`)**:
  - `extract_grounded_keywords()` tokenizes transcript + optional title/description text, strips stopwords and generic/spam words (`viral`, `trending`, `fyp`, `stuff`, etc.), and ranks meaningful bigrams (converted to PascalCase multi-word hashtags like `#LocalCaching`) and frequent unigrams.
  - `DeterministicHashtagGenerator` groups tags into `topic`, `niche_category` (from `candidate_category`), and `general_content` (`#ShortClip`, `#VideoSummary`), enforcing case-insensitive uniqueness up to `min(CONTENT_TARGET_HASHTAG_COUNT, CONTENT_MAX_HASHTAG_COUNT)` (`10`) without forcing tags when keywords are sparse.
  - `validate_hashtags()` checks `^#[A-Za-z0-9]+$`, no spaces, uniqueness, count bounds, and banned spam tags, persisting `hashtags` + `hashtag_items` in `clip_contents`.
- **Relevance Limitations**: Local frequency/stopword extraction cannot verify external search popularity or trend velocity; generated hashtags are not claimed to be trending or guaranteed to increase reach.

## Platform-Specific Content Formatting (Phase 6, Task 6.5)

- **Formatter (`backend/app/services/content_generation/platform_formatter.py`)**:
  - `format_content_for_platform(content_id, target_platform)` converts an existing `ClipContentRecord` into a `PlatformContentPackage` without regenerating content or overwriting the source record.
  - **Profiles (`get_platform_profile`)**:
    - `instagram_reels`: Caption-first `combined_text`, engaging/storytelling caption preference, `PLATFORM_INSTAGRAM_MAX_CAPTION_LENGTH=2200`, `PLATFORM_INSTAGRAM_MAX_HASHTAGS=10`.
    - `youtube_shorts`: Title + description + hashtags `combined_text`, educational/question/bold title preference, `PLATFORM_YOUTUBE_MAX_TITLE_LENGTH=100`, `PLATFORM_YOUTUBE_MAX_DESCRIPTION_LENGTH=5000`, `PLATFORM_YOUTUBE_MAX_HASHTAGS=5`.
    - `tiktok`: Conversational caption + opening line + niche hashtags, `PLATFORM_TIKTOK_MAX_CAPTION_LENGTH=2200`, `PLATFORM_TIKTOK_MAX_HASHTAGS=8`.
  - **Persistence**: Versioned `platform_content_packages` SQLite table (`UNIQUE(clip_id, target_platform, package_version)`, `ON DELETE CASCADE`).
- **Known Limitations**: Formatting profiles are configurable preferences, not guarantees of platform reach or algorithm performance.

## Frontend Workspace Architecture & Routing (Phase 7, Task 7.1)

- **Client-Side Routing (`frontend/src/App.tsx`, `react-router-dom`)**:
  - `/` — Preserved marketing landing page (`Home`).
  - `/app` — Redirects to `/app/dashboard`.
  - `/app/dashboard`, `/app/videos`, `/app/upload`, `/app/clips`, `/app/content`, `/app/settings` — Workspace placeholder views inside `WorkspaceLayout`.
  - `*` — Tape & Timeline `NotFoundPage` (`404`).
- **Workspace Layout (`frontend/src/layouts/WorkspaceLayout.tsx`)**:
  - Cleanly separated from the marketing landing page layout, using the Tape & Timeline visual system (`#FFFFFF`, `#0A0A0A`, `#FF2E63`, `#FFE600`, `#F5F5F5`, 2px black borders, hard offset shadows).
  - Includes persistent desktop sidebar, responsive mobile/tablet drawer with `Escape` key and backdrop close, skip-to-content link, top header slot, and main `<Outlet />` container.
- **Typed API Client (`frontend/src/services/apiClient.ts`, `frontend/src/types/api.ts`)**:
  - Reads `VITE_API_BASE_URL` (default `http://127.0.0.1:8000`; documented in `frontend/.env.example`).
  - Supports JSON requests, `FormData` multipart uploads (`apiClient.upload`), `AbortController` timeouts/cancellation, `health()`, and centralized `ApiError` normalization.
- **Local Development & CORS Note**:
  - The FastAPI backend (`backend/app/main.py`) currently does not configure `CORSMiddleware`. Cross-origin requests from `http://localhost:5173` to `http://127.0.0.1:8000` will require either enabling CORS in a subsequent integration task or configuring a Vite dev proxy.
- **Known Limitations**: Workspace pages in Task 7.1 are intentional structural placeholders without live backend data fetching or authentication.

## Dashboard Layout & Navigation (Phase 7, Task 7.2)

- **Sidebar Navigation (`frontend/src/layouts/WorkspaceLayout.tsx`)**:
  - Persistent desktop sidebar (`lg:flex`) and collapsible mobile/tablet drawer (`< lg`) with `Dashboard`, `My Videos`, `Upload Video`, `Generated Clips`, `AI Content`, `Settings`, and a link back to `/`.
- **Dashboard Components (`frontend/src/components/dashboard/`, `frontend/src/pages/DashboardPage.tsx`)**:
  - `DashboardHeader`: Title, welcome text, `Refresh` button, and primary `Upload Video` link (`/app/upload`).
  - `OverviewStats`: Displays live **Total Uploaded Videos** and **Videos Processing** counts from `GET /api/videos`, plus honest `"Unavailable"` states for **Clips Generated** and **Completed Exports** (no backend list/count endpoints exist yet).
  - `RecentVideosSection`: Fetches up to 5 recent videos via `videoService.listVideos()` (`GET /api/videos?page=1&limit=5`), rendering thumbnails (`GET /api/videos/{video_id}/thumbnail` when `thumbnail_status === "COMPLETED"`), original filename, upload date, duration, status badge, and library link (`/app/videos`), with loading skeletons, empty state, error state, and retry action.
  - `RecentActivitySection`: Honest unavailable placeholder noting that the backend currently provides single-job endpoints (`GET /api/jobs/{job_id}`, `GET /api/render/batches/{job_id}`) without global paginated job list endpoints.
  - `QuickActionsSection`: Direct navigation links to `/app/upload`, `/app/videos`, `/app/clips`, and `/app/content`.
- **Missing Backend Endpoints Identified**:
  - Global list/summary endpoints for generated clips (`GET /api/clips`), completed render batches/exports (`GET /api/render/batches`), and transcription jobs (`GET /api/jobs`).

## Video Upload & YouTube Ingestion UI (Phase 7, Task 7.3)

- **MP4 Upload (`frontend/src/components/upload/Mp4UploadCard.tsx`)**:
  - Supports drag-and-drop and file picker selection with frontend validation (`validateMp4File()` in `frontend/src/utils/uploadValidation.ts`) for `.mp4` extension, `video/mp4`/`application/mp4` MIME type, non-empty file size, and `2048 MB` (`2 GB`) maximum upload size.
  - Uploads via `videoService.uploadVideo()` -> `apiClient.uploadWithProgress()` (`XMLHttpRequest` `FormData` with field name `file` and automatic multipart boundary) to `POST /api/videos/upload`.
  - Tracks upload byte transfer from `0%` to `99%`, transitions to `"Uploaded — finalizing metadata & thumbnail on server..."` while awaiting server confirmation, and reaches `100%` only after `201 Created` is returned.
  - Supports cancellation (`AbortController`), duplicate-submit prevention, error display, retry, and library refresh (`GET /api/videos?page=1&limit=5`).
- **YouTube Ingestion (`frontend/src/components/upload/YouTubeIngestCard.tsx`)**:
  - Validates `youtube.com/watch?v=...`, `youtu.be/...`, and `youtube.com/shorts/...` URLs (rejecting playlists) and requires explicit `confirm_rights` confirmation before posting `{ url, confirm_rights }` to `POST /api/videos/youtube`.
  - Distinguishes request submission/server processing from completion without fabricating progress percentages.
- **Backend CORS Configuration (`backend/app/core/config.py`, `backend/app/main.py`)**:
  - Added `CORS_ALLOWED_ORIGINS` (default `["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:4173", "http://127.0.0.1:4173"]`) and FastAPI `CORSMiddleware`.
- **Frontend Testing**:
  - Run `cd frontend && npm test` (Vitest + React Testing Library).
- **Known Limitations**: Real YouTube downloads require outbound network access and `yt-dlp` on the backend; YouTube ingestion runs synchronously on the backend without intermediate percentage progress.

## Video Library & Video Details (Phase 7, Task 7.4)

- **Video Library (`frontend/src/pages/VideosPage.tsx`, `/app/videos`)**:
  - Connected to `GET /api/videos` with URL-synchronized search (`search`), status filters (`status`, `metadata_status`, `thumbnail_status`), pagination (`page`, `total_pages`), configurable page size (`limit`: `10`, `20`, `50`, `100`), and `Clear Filters`.
  - Displays `StorageSummaryBar` (`GET /api/videos/storage/summary`), `VideoThumbnail` (`GET /api/videos/{video_id}/thumbnail` with fallback placeholder), filename, upload date, file size, duration, resolution, and status badges.
  - Supports `DeleteVideoDialog` connected to `DELETE /api/videos/{video_id}` with filename confirmation, duplicate-request protection, error preservation, and automatic library + storage refresh.
- **Video Details (`frontend/src/pages/VideoDetailsPage.tsx`, `/app/videos/:videoId`)**:
  - Connected to `GET /api/videos/{video_id}` and `GET /api/videos/{video_id}/transcript` (`404` rendered as `Not transcribed`), displaying thumbnail, technical properties, extraction/failure statuses, and delete support.

## Local Startup & Verification (Full Stack)

- **Backend (`http://127.0.0.1:8000`)**:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
  ```
- **Frontend (`http://localhost:5173`)**:
  ```powershell
  cd frontend
  npm install
  npm run dev
  ```
- **Test Commands**:
  - Frontend: `cd frontend; npm test; npx tsc -b --force; npm run lint; npm run build`
  - Backend: `cd backend; .\.venv\Scripts\python.exe -m compileall -q app` and individual test suites in `backend/tests/` (`test_unified_clipping_pipeline.py`, `test_e2e_ingestion.py`, `test_transcription_api.py`, `test_e2e_moment_detection.py`, `test_e2e_rendering_pipeline.py`, `test_e2e_content_generation.py`).

## Unified One-Click AI Clipping System

- **Endpoints (`backend/app/api/routes/clipping.py`)**:
  - `POST /api/clipping-jobs` (`multipart/form-data`: `file`, `requested_clip_count` ∈ `{10, 30, 50, 100}`) — Reuses `upload_video()` and queues a unified `ClippingWorker` job.
  - `GET /api/clipping-jobs/{job_id}` — Returns live stage (`queued`, `extracting_audio`, `transcribing`, `detecting_moments`, `creating_clips`, `adding_subtitles`, `completed`/`partially_completed`/`failed`), `progress_percentage`, `status_message`, and finished clips.
  - `POST /api/clipping-jobs/{job_id}/retry` — Retries failed/partial jobs without duplicating completed clips.
  - `GET /api/clips/{item_id}/stream` — Serves finished `720x1280` 9:16 subtitled MP4s with HTTP `206 Partial Content` byte-range support.
  - `GET /api/clips/{item_id}/download` — Downloads finished MP4 clips as attachments.
- **Root-Page Customer Studio (`frontend/src/components/studio/ClipporaStudioSection.tsx`)**:
  - Embedded below the landing page at `/#clippora-studio` with Attach Video, Choose Clip Count, `Start Clipping`, live stage progress, `localStorage` refresh persistence, playable 9:16 previews, MP4 downloads, and batch ZIP download.
