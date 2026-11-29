# YouTube Ingestion Timeout Fix

## Root cause

The Studio request `POST /api/clipping-jobs/youtube` and the Upload request
`POST /api/videos/youtube` both called the synchronous yt-dlp downloader from
inside an `async` FastAPI route. Each request waited for download, metadata
extraction, and thumbnail generation before returning. Both frontend clients
set a 300,000 ms timeout, so a long download could exceed the timeout while also
blocking FastAPI's event loop.

The running server logs showed two requests eventually returning `202 Accepted`
and a later request returning `400 Bad Request`. The access log records only
the status code, not the response body; it therefore does not identify the
specific reason for that 400. The route implementation confirms that the
successful 202 response was still sent only after synchronous ingestion.

## Changes

- Both submission routes validate the URL and rights confirmation, persist a
  job in SQLite, enqueue local work, and return `202 Accepted` with a job ID
  without waiting for yt-dlp.
- A bounded local YouTube ingestion worker records `QUEUED`, `DOWNLOADING`,
  `INGESTED`, `FAILED`, and `CANCELLED`. The shared status endpoint exposes the
  current state, available byte progress, errors, resulting video ID, and
  associated clipping job ID.
- A unique canonical URL prevents duplicate jobs/downloads. Failed or cancelled
  jobs can be retried; queued/running cancellation is cooperative. On startup,
  interrupted downloads are requeued and pending jobs are dispatched.
- yt-dlp progress is reported only when it supplies both downloaded bytes and
  a non-zero total. Partial downloads and failed/cancelled ingestion artifacts
  are cleaned up.
- Studio automatically queues clipping with the selected clip count after
  successful ingestion. Studio and Upload poll status, restore the active job
  from local storage after refresh, and display useful failure messages/retry
  actions. Their YouTube submission calls no longer use a 300-second timeout.
- Existing URL validation, rights confirmation, duration/size limits, SQLite
  persistence, and local-only worker/storage configuration are retained.

## Files changed

- Backend: `backend/app/api/routes/videos.py`,
  `backend/app/api/routes/clipping.py`, `backend/app/db/database.py`,
  `backend/app/main.py`, `backend/app/services/youtube_service.py`,
  `backend/app/services/youtube_ingestion_service.py`,
  `backend/app/services/youtube_ingestion_worker.py`,
  `backend/app/services/workers/base.py`, and
  `backend/app/services/workers/local.py`.
- Frontend: `frontend/src/types/api.ts`,
  `frontend/src/services/videoService.ts`,
  `frontend/src/services/clippingService.ts`,
  `frontend/src/components/upload/YouTubeIngestCard.tsx`,
  `frontend/src/components/studio/ClipporaStudioSection.tsx`,
  `frontend/src/pages/UploadPage.tsx`, and the related Studio/Upload tests.
- Tests/docs: `backend/tests/test_youtube_ingestion_jobs.py`,
  `backend/tests/test_youtube.py`, `PROJECT_STATUS.md`, and this report.

## Verification

- `backend\.venv\Scripts\python.exe backend\tests\test_youtube_ingestion_jobs.py`:
  **11 tests passed**, covering immediate 202 acceptance on both routes,
  canonical-URL deduplication, validation, persisted progress, restart
  recovery, retry, known-total-only progress, cancellation, duplicate worker
  dispatch, dispatcher lifecycle, and automatic clipping handoff.
- `backend\.venv\Scripts\python.exe backend\tests\test_youtube.py`:
  existing YouTube URL validation, downloader mocks, ingestion pipeline,
  downstream failure resilience, and live-server input-validation checks
  passed.
- Existing worker dispatcher regression:
  `python -m pytest backend\tests\test_storage_worker_abstraction.py -k local_worker_dispatcher_lifecycle_and_errors -q`:
  **1 passed**.
- `frontend` `npm test`: **6 test files, 24 tests passed**.
- `frontend` `npm run build`: passed.
- `frontend` `npm run lint`: passed with existing warnings in unrelated files;
  no new warnings were reported in the changed components.

## Limitations

- Live short, long, and slow YouTube downloads were not run. The download,
  progress, interruption, and failure cases were tested with local fixtures and
  mocked yt-dlp behavior; no third-party video was downloaded for testing.
- The worker is an in-process, single-concurrency local worker. SQLite job
  state survives restarts and interrupted downloads are requeued, but this is
  not a separately supervised worker service.
- The access logs did not retain the 400 response body, so the exact cause of
  that historical failed request cannot be determined from those logs.
- One job is retained per canonical YouTube URL to prevent duplicate
  downloads; a successful URL is reused rather than explicitly re-ingested.
