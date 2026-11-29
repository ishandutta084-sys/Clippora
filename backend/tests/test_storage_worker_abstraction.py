"""
Phase 9.1: Storage & Worker Abstraction Layer Tests.

Covers:
1. LocalStorageBackend operations (bytes, files, thumbnails, clips, exports).
2. Storage key validation & path-traversal protection.
3. Missing file behavior & file deletion.
4. S3CompatibleStorageAdapter & RemoteWorkerDispatcherStub boundaries.
5. LocalWorkerDispatcher lifecycle, dispatch, status, cancellation & failure handling.
6. Configuration validation (STORAGE_BACKEND, WORKER_MODE).
7. Existing upload/download/thumbnail/delete and clipping orchestration workflows.
"""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

_tmp_dir = tempfile.mkdtemp(prefix="clippora_phase91_")
os.environ["STORAGE_DIR"] = _tmp_dir

from app.core.config import Settings, settings  # noqa: E402
from app.db.database import init_db, insert_video  # noqa: E402
from app.main import app  # noqa: E402
from app.services.clipping_orchestrator import (  # noqa: E402
    ClippingNotFoundError,
    submit_clipping_job_for_video,
)
from app.services.storage import (  # noqa: E402
    InvalidStorageKeyError,
    LocalStorageBackend,
    S3CompatibleStorageAdapter,
    StorageConfigurationError,
    StorageNotFoundError,
    build_clip_key,
    build_export_key,
    build_thumbnail_key,
    build_video_key,
    get_storage_backend,
    validate_storage_key,
)
from app.services.workers import (  # noqa: E402
    LocalWorkerDispatcher,
    RemoteWorkerDispatcherStub,
    WorkerConfigurationError,
    WorkerDispatchError,
    get_worker_dispatcher,
)


def _valid_mp4_bytes(size: int = 256) -> bytes:
    ftyp = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isommp41"
    mdat_len = max(8, size - len(ftyp))
    return ftyp + mdat_len.to_bytes(4, "big") + b"mdat" + (b"\x00" * (mdat_len - 8))


# =========================================================================
# 1. Storage Key & LocalStorageBackend Tests
# =========================================================================


def test_storage_key_helpers_and_validation():
    assert validate_storage_key("videos/abc.mp4") == "videos/abc.mp4"
    assert validate_storage_key("rendered//clip_1.mp4") == "rendered/clip_1.mp4"
    assert build_video_key("abc.mp4") == "videos/abc.mp4"
    assert build_thumbnail_key("abc.jpg") == "thumbnails/abc.jpg"
    assert build_clip_key("clip_1.mp4") == "rendered/clip_1.mp4"
    assert build_export_key("batch.zip") == "exports/batch.zip"

    for bad in ["", "  ", "../secret.txt", "videos/../etc/passwd", "/abs/path.mp4", "C:\\win\\path.mp4", "bad\x00.mp4"]:
        with pytest.raises(InvalidStorageKeyError):
            validate_storage_key(bad)


def test_local_storage_crud_missing_and_deletion(tmp_path: Path):
    backend = LocalStorageBackend(base_dir=tmp_path)

    # Missing file behavior
    missing_key = build_video_key("missing.mp4")
    assert backend.exists(missing_key) is False
    assert backend.get_info(missing_key) is None
    assert backend.delete(missing_key) is False
    with pytest.raises(StorageNotFoundError):
        backend.read_bytes(missing_key)
    with pytest.raises(StorageNotFoundError):
        backend.get_local_path(missing_key, must_exist=True)

    # Save bytes (video, thumbnail, clip, export)
    vid_key = build_video_key("v1.mp4")
    info = backend.save_bytes(vid_key, b"video-bytes", content_type="video/mp4")
    assert info.key == vid_key
    assert info.size_bytes == 11
    assert backend.exists(vid_key) is True
    assert backend.read_bytes(vid_key) == b"video-bytes"
    assert backend.get_download_url(vid_key, api_url="/api/videos/v1/download") == "/api/videos/v1/download"
    assert backend.get_download_url(vid_key) == "/storage/videos/v1.mp4"

    # Save from local file
    src = tmp_path / "src_thumb.jpg"
    src.write_bytes(b"jpeg-data")
    thumb_key = build_thumbnail_key("v1.jpg")
    t_info = backend.save_file(thumb_key, src, content_type="image/jpeg")
    assert t_info.size_bytes == 9
    assert backend.exists(thumb_key) is True

    # List keys by prefix
    assert backend.list_keys("videos") == ["videos/v1.mp4"]
    assert backend.list_keys("thumbnails") == ["thumbnails/v1.jpg"]

    # Delete behavior
    assert backend.delete(vid_key) is True
    assert backend.exists(vid_key) is False
    assert backend.delete(vid_key) is False


def test_s3_and_remote_stubs_are_not_connected():
    s3 = S3CompatibleStorageAdapter(bucket="clippora-dev")
    with pytest.raises(NotImplementedError):
        s3.exists("videos/test.mp4")
    with pytest.raises(NotImplementedError):
        s3.get_download_url("videos/test.mp4")

    remote = RemoteWorkerDispatcherStub()
    assert remote.is_running() is False
    with pytest.raises(NotImplementedError):
        remote.dispatch_clipping_job("job-1")


# =========================================================================
# 2. Configuration Validation Tests
# =========================================================================


def test_configuration_validation_defaults_and_errors():
    default_cfg = Settings()
    assert default_cfg.storage_backend == "local"
    assert default_cfg.worker_mode == "local"
    default_cfg.validate_runtime_configuration()

    with pytest.raises(ValueError, match="STORAGE_BACKEND"):
        Settings(STORAGE_BACKEND="r2")

    with pytest.raises(ValueError, match="WORKER_MODE"):
        Settings(WORKER_MODE="redis")

    with patch.object(settings, "storage_backend", "invalid"):
        with pytest.raises(StorageConfigurationError):
            get_storage_backend()

    with patch.object(settings, "worker_mode", "invalid"):
        with pytest.raises(WorkerConfigurationError):
            get_worker_dispatcher()


# =========================================================================
# 3. Worker Dispatch & Failure Handling Tests
# =========================================================================


def test_local_worker_dispatcher_lifecycle_and_errors():
    init_db()
    dispatcher = get_worker_dispatcher()
    assert isinstance(dispatcher, LocalWorkerDispatcher)
    dispatcher.start()
    try:
        assert dispatcher.is_running() is True
        assert dispatcher.is_running("clipping") is True
        assert dispatcher.is_running("transcription") is True
        assert dispatcher.is_running("rendering") is True

        with pytest.raises(WorkerDispatchError):
            dispatcher.is_running("unknown_kind")

        # Non-existent video should raise ClippingNotFoundError cleanly
        with pytest.raises(ClippingNotFoundError):
            submit_clipping_job_for_video("nonexistent-video-id", 10)
    finally:
        dispatcher.shutdown(wait=True)
        assert dispatcher.is_running() is False


def test_clipping_job_fails_cleanly_when_source_file_missing():
    init_db()
    import uuid
    vid_id = f"missing-file-video-91-{uuid.uuid4().hex[:8]}"
    insert_video(
        video_id=vid_id,
        original_filename="missing.mp4",
        stored_filename=f"{vid_id}.mp4",
        file_size=1234,
        mime_type="video/mp4",
    )

    dispatcher = get_worker_dispatcher()
    dispatcher.start()
    try:
        job_row = submit_clipping_job_for_video(vid_id, 10)
        # Wait for the local background thread to mark the job failed
        import time

        deadline = time.time() + 5.0
        status_row = None
        while time.time() < deadline:
            status_row = dispatcher.get_job_status("clipping", job_row["id"])
            if status_row and status_row["status"] in ("failed", "completed"):
                break
            time.sleep(0.05)

        assert status_row is not None
        assert status_row["status"] == "failed"
        assert "missing" in (status_row.get("error_message") or "").lower()
    finally:
        dispatcher.shutdown(wait=True)


# =========================================================================
# 4. Existing Upload / Download / Delete & Clipping API Compatibility
# =========================================================================


def test_upload_summary_delete_and_clipping_api_compatibility():
    with TestClient(app) as client:
        # Health check
        health = client.get("/health")
        assert health.status_code == 200

        # Upload a synthetic MP4 (metadata/thumbnail will mark failed gracefully, upload succeeds)
        mp4_bytes = _valid_mp4_bytes(512)
        upload_resp = client.post(
            "/api/videos/upload",
            files={"file": ("phase91_test.mp4", mp4_bytes, "video/mp4")},
        )
        assert upload_resp.status_code == 201
        payload = upload_resp.json()
        video_id = payload["video_id"]

        storage = get_storage_backend()
        assert storage.exists(build_video_key(f"{video_id}.mp4")) is True

        # Storage summary still works
        summary = client.get("/api/videos/storage/summary")
        assert summary.status_code == 200
        assert summary.json()["total_video_files"] >= 1

        # Delete removes file via LocalStorageBackend
        del_resp = client.delete(f"/api/videos/{video_id}")
        assert del_resp.status_code == 200
        assert del_resp.json()["deleted_video_file"] is True
        assert storage.exists(build_video_key(f"{video_id}.mp4")) is False

        # Missing export ZIP still returns 404
        missing_export = client.get("/api/render/batches/nonexistent-job/export/download")
        assert missing_export.status_code == 404
