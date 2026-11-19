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

## API Documentation

http://127.0.0.1:8000/docs

## Health Check

http://127.0.0.1:8000/health

## Development Status

Currently in Phase 1: Foundation and Architecture.
