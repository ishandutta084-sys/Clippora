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
Phase 5 (Rendering & Export) is in progress: Tasks 5.1 (FFmpeg rendering foundation) and 5.2 (timestamp-based clip extraction) are complete.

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
