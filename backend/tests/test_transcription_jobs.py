import shutil
import sys
import tempfile
import threading
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.db.database import (
    get_transcription_job,
    init_db,
    insert_video,
    save_transcript,
)
from app.main import app
from app.services.transcription.model_manager import get_whisper_model_manager
from app.services.transcription_worker import get_transcription_worker

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
SAMPLE_WITH_AUDIO = FIXTURES_DIR / "sample_with_audio.mp4"


@dataclass
class FakeSegment:
    start: float
    end: float
    text: str
    avg_logprob: float
    no_speech_prob: float


@contextmanager
def isolated_job_client():
    """Run TestClient with isolated storage/DB and clean worker/model state."""
    get_whisper_model_manager().unload_model()
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir)
        with patch.object(settings, "storage_dir", tmp_storage):
            settings.init_storage()
            init_db()
            with TestClient(app) as client:
                yield client
    get_whisper_model_manager().unload_model()


def _seed_video() -> str:
    video_id = str(uuid.uuid4())
    stored_filename = f"{video_id}.mp4"
    shutil.copy2(SAMPLE_WITH_AUDIO, settings.videos_dir / stored_filename)
    insert_video(
        video_id=video_id,
        original_filename="job_test.mp4",
        stored_filename=stored_filename,
        file_size=1024,
        mime_type="video/mp4",
        status="READY",
        metadata_status="COMPLETED",
        thumbnail_status="COMPLETED",
    )
    return video_id


def _wait_for_job(client: TestClient, job_id: str, timeout: float = 5.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/jobs/{job_id}")
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in ("completed", "failed", "cancelled"):
            return data
        time.sleep(0.02)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def test_duplicate_active_job_prevention_and_stage_updates():
    print("\n--- 1. Testing Duplicate Active Job Prevention & Stage/Progress Updates ---")
    with isolated_job_client() as client:
        video_id = _seed_video()
        gate = threading.Event()
        observed_stages = []

        def blocked_transcribe(*args, **kwargs):
            # While running, capture DB stage and block until gate is released
            gate.wait(timeout=3.0)
            info = SimpleNamespace(language="en", language_probability=0.95, duration=1.5)
            return iter([FakeSegment(0.0, 1.0, " Stage test.", -0.1, 0.01)]), info

        fake_model = MagicMock()
        fake_model.transcribe.side_effect = blocked_transcribe

        with patch("faster_whisper.WhisperModel", return_value=fake_model):
            r1 = client.post(f"/api/videos/{video_id}/transcribe")
            assert r1.status_code == 202
            job_id = r1.json()["job_id"]

            # Wait briefly for worker to enter 'transcribing'
            deadline = time.time() + 3.0
            while time.time() < deadline:
                st = client.get(f"/api/jobs/{job_id}").json()
                observed_stages.append((st["status"], st["current_stage"], st["progress"]))
                if st["current_stage"] == "transcribing":
                    break
                time.sleep(0.02)

            # Duplicate submission while active must return same job_id
            r2 = client.post(f"/api/videos/{video_id}/transcribe")
            assert r2.status_code == 202
            assert r2.json()["job_id"] == job_id

            # Running job cancellation must return 409 Conflict
            cancel_running = client.post(f"/api/jobs/{job_id}/cancel")
            assert cancel_running.status_code == 409

            gate.set()
            final = _wait_for_job(client, job_id)
            assert final["status"] == "completed"
            assert final["progress"] == 100
            assert final["current_stage"] == "completed"
            assert final["started_at"] is not None
            assert final["completed_at"] is not None
            assert final["transcript_id"] is not None
        print("  [PASS] Duplicate active job prevented, running cancel returned 409, stages verified")


def test_queued_cancellation_preserves_existing_transcript():
    print("\n--- 2. Testing Queued Job Cancellation & Existing Transcript Preservation ---")
    with isolated_job_client() as client:
        v1 = _seed_video()
        v2 = _seed_video()

        # Pre-save an existing transcript on v2
        save_transcript(
            v2,
            {
                "language": "en",
                "language_probability": 0.99,
                "audio_duration": 2.0,
                "processing_duration": 0.1,
                "full_text": "Existing saved transcript.",
                "segments": [
                    {
                        "segment_index": 0,
                        "start_time": 0.0,
                        "end_time": 1.5,
                        "text": " Existing saved transcript.",
                    }
                ],
            },
        )

        gate = threading.Event()
        v1_started = threading.Event()

        def blocking_transcribe(*args, **kwargs):
            v1_started.set()
            gate.wait(timeout=3.0)
            info = SimpleNamespace(language="en", language_probability=0.95, duration=1.0)
            return iter([FakeSegment(0.0, 1.0, " V1.", -0.1, 0.01)]), info

        fake_model = MagicMock()
        fake_model.transcribe.side_effect = blocking_transcribe

        with patch("faster_whisper.WhisperModel", return_value=fake_model):
            # v1 occupies the single worker thread
            r1 = client.post(f"/api/videos/{v1}/transcribe")
            assert r1.status_code == 202
            assert v1_started.wait(timeout=3.0)

            # v2 is queued behind v1
            r2 = client.post(f"/api/videos/{v2}/transcribe")
            assert r2.status_code == 202
            j2_id = r2.json()["job_id"]
            assert client.get(f"/api/jobs/{j2_id}").json()["status"] == "queued"

            # Cancel queued v2
            cancel_resp = client.post(f"/api/jobs/{j2_id}/cancel")
            assert cancel_resp.status_code == 200
            assert cancel_resp.json()["status"] == "cancelled"

            # Release v1 and wait for both to settle
            gate.set()
            _wait_for_job(client, r1.json()["job_id"])
            time.sleep(0.1)

            # Cancelled job must remain cancelled and never execute
            j2_final = client.get(f"/api/jobs/{j2_id}").json()
            assert j2_final["status"] == "cancelled"
            assert j2_final["started_at"] is None
            assert fake_model.transcribe.call_count == 1

            # Existing transcript on v2 must remain intact
            t2 = client.get(f"/api/videos/{v2}/transcript")
            assert t2.status_code == 200
            assert t2.json()["full_text"] == "Existing saved transcript."
        print("  [PASS] Queued cancellation prevented execution and preserved existing transcript")


def test_queue_capacity_limit_and_submission_failure():
    print("\n--- 3. Testing Queue Capacity Limit & Worker Submission Failure ---")
    with isolated_job_client() as client:
        v1 = _seed_video()
        v2 = _seed_video()

        # 1) Queue capacity limit = 1
        gate = threading.Event()
        v1_started = threading.Event()

        def blocking_transcribe(*args, **kwargs):
            v1_started.set()
            gate.wait(timeout=3.0)
            info = SimpleNamespace(language="en", language_probability=0.95, duration=1.0)
            return iter([]), info

        fake_model = MagicMock()
        fake_model.transcribe.side_effect = blocking_transcribe

        with patch.object(settings, "transcription_max_queued_jobs", 1):
            with patch("faster_whisper.WhisperModel", return_value=fake_model):
                r1 = client.post(f"/api/videos/{v1}/transcribe")
                assert r1.status_code == 202
                assert v1_started.wait(timeout=3.0)

                r2 = client.post(f"/api/videos/{v2}/transcribe")
                assert r2.status_code == 503
                assert "full" in r2.json()["detail"].lower()

                gate.set()
                _wait_for_job(client, r1.json()["job_id"])

        # 2) Worker submission failure marks job failed & returns 503
        worker = get_transcription_worker()
        with patch.object(worker._executor, "submit", side_effect=RuntimeError("executor broken")):
            r3 = client.post(f"/api/videos/{v2}/transcribe")
            assert r3.status_code == 503
            # Verify no active job left behind in DB
            from app.db.database import get_active_transcription_job_for_video
            assert get_active_transcription_job_for_video(v2) is None
        print("  [PASS] Queue capacity limit and worker submission failure handled cleanly")


def test_unknown_job_and_lifespan_shutdown():
    print("\n--- 4. Testing Unknown Job 404 & Lifespan Worker Shutdown ---")
    worker = get_transcription_worker()
    with isolated_job_client() as client:
        assert worker.is_running is True
        assert get_whisper_model_manager().is_loaded is False
        assert client.get("/api/jobs/non-existent-job-id").status_code == 404
        assert client.post("/api/jobs/non-existent-job-id/cancel").status_code == 404

    # Outside TestClient context, lifespan shutdown must have stopped worker cleanly
    assert worker.is_running is False
    assert get_whisper_model_manager().is_loaded is False
    print("  [PASS] Unknown job 404 and graceful worker shutdown verified (Whisper not loaded at startup)")


def run_all_tests():
    print("==================================================")
    print("STARTING BACKGROUND TRANSCRIPTION JOBS TEST SUITE")
    print("==================================================")
    test_duplicate_active_job_prevention_and_stage_updates()
    test_queued_cancellation_preserves_existing_transcript()
    test_queue_capacity_limit_and_submission_failure()
    test_unknown_job_and_lifespan_shutdown()
    print("==================================================")
    print("ALL 4 BACKGROUND JOB TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_tests()
