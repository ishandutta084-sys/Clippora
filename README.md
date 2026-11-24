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

## Development Status

Phase 1 (Foundation & Architecture) and Phase 2 (Video Ingestion & Local Storage) are fully complete and verified.
Phase 3 (AI Transcription & Moment Detection) is in progress: Tasks 3.1, 3.2, 3.3, and 3.4 are complete.
