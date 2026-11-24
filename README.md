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

## Development Status

Phase 1 (Foundation & Architecture) and Phase 2 (Video Ingestion & Local Storage) are fully complete and verified.
Currently preparing for Phase 3: AI Transcription & Moment Detection.
