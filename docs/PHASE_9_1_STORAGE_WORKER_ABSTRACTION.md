# Clippora — Phase 9.1: Storage & Worker Abstraction Layer

**Date:** `2026-11-29`  
**Status:** Implemented & locally verified (no cloud resources, no external connections, SQLite retained).

---

## 1. Architecture Changes

Phase 9.1 introduces provider-independent **Storage** and **Worker Dispatch** abstraction layers behind Clippora's existing FastAPI routes and orchestrator while keeping 100% of local execution, paths, SQLite records, and frontend/API contracts unchanged:

- **Storage Package (`backend/app/services/storage/`):**
  - `base.py`: `StorageBackend` ABC, `StorageObjectInfo`, exception hierarchy (`StorageError`, `InvalidStorageKeyError`, `StorageNotFoundError`, `StorageConfigurationError`), and stable key helpers (`validate_storage_key`, `build_video_key`, `build_thumbnail_key`, `build_clip_key`, `build_export_key`, `build_audio_key`, `build_subtitle_key`).
  - `local.py`: `LocalStorageBackend` preserving Clippora's `storage/{videos,thumbnails,rendered,exports,audio,subtitles,...}` layout and enforcing path-traversal checks.
  - `s3.py`: `S3CompatibleStorageAdapter` stub interface prepared for future Cloudflare R2 integration (no `boto3` dependency or live R2 calls).
  - `__init__.py`: `get_storage_backend()` factory driven by `settings.storage_backend`.

- **Worker Dispatch Package (`backend/app/services/workers/`):**
  - `base.py`: `WorkerDispatcher` ABC, `WorkerDispatchResult`, `RemoteWorkerDispatcherStub`, and exceptions (`WorkerDispatchError`, `WorkerQueueFullError`, `WorkerUnavailableError`, `WorkerConfigurationError`).
  - `local.py`: `LocalWorkerDispatcher` delegating directly to the existing bounded `ThreadPoolExecutor` singletons (`get_clipping_worker()`, `get_transcription_worker()`, `get_rendering_worker()`) without duplicating job execution logic.
  - `__init__.py`: `get_worker_dispatcher()` factory driven by `settings.worker_mode`.

- **Configuration (`backend/app/core/config.py` & `backend/.env.example`):**
  - Added `STORAGE_BACKEND=local` and `WORKER_MODE=local` defaults with Pydantic `@field_validator`s and `settings.validate_runtime_configuration()` called during FastAPI `lifespan` startup.

---

## 2. Wired Integration Points (Local Implementation Preserved)

| Component | Integration Change | Backward-Compatibility Behavior |
| :--- | :--- | :--- |
| `backend/app/main.py` | Calls `settings.validate_runtime_configuration()`, `get_storage_backend()`, and `get_worker_dispatcher().start()` / `.shutdown(wait=True)` | Identical startup/shutdown lifecycle for all 3 local `ThreadPoolExecutor` pools |
| `backend/app/api/routes/videos.py` | Uses `get_storage_backend()` + `build_video_key` / `build_thumbnail_key` for upload, YouTube ingest target, thumbnail serving, and deletion | Same disk paths (`storage/videos/<id>.mp4`, `storage/thumbnails/<id>.jpg`), same HTTP codes and `FileResponse` |
| `backend/app/api/routes/clipping.py` | Uses `get_storage_backend()` + `build_thumbnail_key` for clip thumbnail generation/serving | Same `storage/thumbnails/clip_<item_id>.jpg` path and `FileResponse` |
| `backend/app/api/routes/rendering.py` | Uses `get_storage_backend()` + `build_export_key` for ZIP export download resolution | Same `storage/exports/<archive>.zip` path and `FileResponse` |
| `backend/app/services/clipping_orchestrator.py` | Uses `get_worker_dispatcher()` for submit/cancel/retry and `get_storage_backend()` for source video resolution | Preserves all status transitions, cancellation events, error sanitization, and progressive clip payloads |

---

## 3. Future Cloudflare R2 Integration Points (Phase 9.2+)

To enable `STORAGE_BACKEND=r2` in a future phase:
1. Implement `S3CompatibleStorageAdapter` in `backend/app/services/storage/s3.py` using `boto3` (with `endpoint_url=https://<account_id>.r2.cloudflarestorage.com`, `region_name="auto"`).
2. Add R2 presigned `PUT` endpoint (`POST /api/videos/upload-url`) so the React Studio uploads large MP4s directly to R2 using `build_video_key(...)`.
3. Update `get_download_url(key)` on `S3CompatibleStorageAdapter` to return short-lived presigned `GET` URLs (or Cloudflare R2 custom-domain CDN URLs) for `stream_url`, `download_url`, `thumbnail_url`, and batch ZIP exports.
4. For local FFmpeg/Faster-Whisper workers consuming R2 objects, either stream via presigned URL or materialize to a `try/finally`-cleaned temp path inside `get_local_path()`.

---

## 4. Future Remote Worker Integration Points (Phase 9.2+)

To enable `WORKER_MODE=remote` (e.g., Upstash Redis + Modal GPU / remote CPU workers):
1. Implement a Redis-backed `RemoteWorkerDispatcher` implementing `WorkerDispatcher`:
   - `dispatch_clipping_job` / `dispatch_transcription_job` / `dispatch_rendering_job` enqueue `{job_id, video_id, storage_key, requested_clip_count}` payloads into Redis priority queues (`clippora:jobs:high`, `clippora:jobs:default`).
   - `cancel_job` sets a `clippora:cancel:<job_id>` flag in Redis checked by remote workers at chunk/clip boundaries.
   - `get_job_status` continues reading authoritative state from the shared database (PostgreSQL).
2. Remote workers report chunk/clip progress back to the shared database so `build_clipping_job_status_payload()` and frontend polling remain unchanged.

---

## 5. PostgreSQL Migration Considerations (Documented Only — SQLite Retained)

Inspection of `backend/app/db/database.py` identified the following items that must be addressed when migrating from SQLite to PostgreSQL (e.g., Neon Postgres) in a future phase:

1. **Connection & Pooling:** `get_db_connection()` currently opens a per-call `sqlite3.connect(settings.db_path, timeout=10.0)` and executes `PRAGMA journal_mode=WAL;` / `PRAGMA foreign_keys = ON;`. PostgreSQL requires a connection pool (`psycopg` / `psycopg_pool` or `asyncpg` / SQLAlchemy) and removal of SQLite `PRAGMA` statements.
2. **Parameter Placeholders:** Queries currently use `?` positional placeholders (`sqlite3`). PostgreSQL drivers (`psycopg`) use `%s` (or SQLAlchemy `:named` parameters).
3. **Schema Inspection & Migrations:** `init_db()` currently uses `PRAGMA table_info(<table>)` + `ALTER TABLE ... ADD COLUMN` loops. PostgreSQL migration should use **Alembic** (or `information_schema.columns` checks).
4. **Upsert & Returning Clauses:** Any `INSERT OR REPLACE` / `INSERT OR IGNORE` / `sqlite3.IntegrityError` handling in `database.py` must be translated to PostgreSQL `ON CONFLICT (...) DO UPDATE / DO NOTHING` and `psycopg.errors.UniqueViolation`.
5. **Types & Timestamps:** SQLite `TEXT` timestamps (`CURRENT_TIMESTAMP`) and `REAL`/`INTEGER` columns map cleanly to PostgreSQL `TIMESTAMPTZ`, `DOUBLE PRECISION`, and `BIGINT`/`INTEGER`.

---

## 6. Tests & Verification Results

- **Phase 9.1 Abstraction Suite (`backend/tests/test_storage_worker_abstraction.py`):** **7 / 7 passed** (`1.08s`), covering storage keys, path-traversal rejection, `LocalStorageBackend` CRUD/missing/deletion, `S3CompatibleStorageAdapter` & `RemoteWorkerDispatcherStub` boundaries, startup config validation, `LocalWorkerDispatcher` lifecycle/failure handling, and FastAPI upload/summary/delete/export compatibility.
- **Full Backend Test Suite (`backend/tests`):** **203 passed, 5 failed** (`78.44s`), with **0 regressions** from Phase 9.1. The 5 pre-existing failures are:
  1. `test_batch_rendering.py::test_partial_failure_retry_and_no_duplicate_outputs` — parallel worker completion order (`['c2', 'c1', 'c2']` vs `['c1', 'c2', 'c2']` under Phase 8.2E `concurrency=2`).
  2. `test_rendering_foundation.py::test_rendering_configuration_defaults` — expects Phase 5 default `rendering_preset == "medium"` instead of Phase 8.2E `veryfast`.
  3. `test_transcription_profiles.py::test_silent_audio_no_fabricated_speech` — `shutil.copytree` self-copy `WinError 32` when `settings.storage_dir` points to `backend/storage`.
  4. `test_transcription_setup.py::test_whisper_configuration` — expects Phase 3 default `whisper_model_size == "small"` instead of Phase 8.2C `base`.
  5. `test_youtube.py::test_http_endpoint_validation` — expects a live server listening on `127.0.0.1:8000` (`ConnectionRefusedError`).

---

## 7. Remaining Limitations

- Only `STORAGE_BACKEND=local` and `WORKER_MODE=local` are active in Phase 9.1; `S3CompatibleStorageAdapter` and `RemoteWorkerDispatcherStub` intentionally raise `NotImplementedError`.
- Internal processing services (`batch_rendering_service.py`, `audio_service.py`, `clip_extraction_service.py`, `rendering_service.py`) still operate directly on local filesystem paths under `settings.storage_dir` for FFmpeg/Whisper subprocesses, which is expected while `STORAGE_BACKEND=local` is active.
- SQLite (`storage/clippora.db`) remains the single-node database.
