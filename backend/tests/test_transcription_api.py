import shutil
import sqlite3
import sys
import tempfile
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
from app.db.database import get_transcript_by_video_id, get_video_by_id, init_db, insert_video
from app.main import app
from app.services.transcription.model_manager import get_whisper_model_manager

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
SAMPLE_WITH_AUDIO = FIXTURES_DIR / "sample_with_audio.mp4"
SAMPLE_NO_AUDIO = FIXTURES_DIR / "sample_no_audio.mp4"


@dataclass
class FakeSegment:
    start: float
    end: float
    text: str
    avg_logprob: float
    no_speech_prob: float


def _make_fake_model(segments_factory, language="en", language_probability=0.96, duration=2.0):
    model = MagicMock()

    def fake_transcribe(*args, **kwargs):
        info = SimpleNamespace(
            language=kwargs.get("language") or language,
            language_probability=1.0 if kwargs.get("language") else language_probability,
            duration=duration,
        )
        return segments_factory(), info

    model.transcribe.side_effect = fake_transcribe
    return model


@contextmanager
def isolated_api_client():
    """Run TestClient against an isolated temporary storage directory and SQLite DB."""
    get_whisper_model_manager().unload_model()
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir)
        with patch.object(settings, "storage_dir", tmp_storage):
            settings.init_storage()
            init_db()
            with TestClient(app) as client:
                yield client
    get_whisper_model_manager().unload_model()


def _seed_video(fixture_path: Path | None = SAMPLE_WITH_AUDIO, filename: str = "demo.mp4") -> str:
    video_id = str(uuid.uuid4())
    stored_filename = f"{video_id}.mp4"
    if fixture_path is not None:
        shutil.copy2(fixture_path, settings.videos_dir / stored_filename)
    insert_video(
        video_id=video_id,
        original_filename=filename,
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
        assert resp.status_code == 200, resp.text
        data = resp.json()
        if data["status"] in ("completed", "failed", "cancelled"):
            return data
        time.sleep(0.02)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def test_transcribe_auto_detect_retrieve_and_delete():
    print("\n--- 1. Testing Async Transcribe (202), Job Completion, Retrieve & Delete ---")
    with isolated_api_client() as client:
        video_id = _seed_video(SAMPLE_WITH_AUDIO)
        fake_model = _make_fake_model(
            lambda: iter([
                FakeSegment(0.0, 1.1, " Hello Clippora.", -0.15, 0.01),
                FakeSegment(1.1, 2.0, " Testing API.", -0.22, 0.02),
            ]),
            language="en",
            language_probability=0.96,
            duration=2.0,
        )

        with patch("faster_whisper.WhisperModel", return_value=fake_model):
            resp = client.post(f"/api/videos/{video_id}/transcribe")
            assert resp.status_code == 202, resp.text
            sub = resp.json()
            assert sub["video_id"] == video_id
            assert sub["status_url"] == f"/api/jobs/{sub['job_id']}"

            final_job = _wait_for_job(client, sub["job_id"])
            assert final_job["status"] == "completed", final_job
            assert final_job["progress"] == 100
            assert final_job["transcript_id"] is not None

        assert list(settings.audio_dir.glob("*.wav")) == []

        get_resp = client.get(f"/api/videos/{video_id}/transcript")
        assert get_resp.status_code == 200, get_resp.text
        detail = get_resp.json()
        assert detail["transcript_id"] == final_job["transcript_id"]
        assert detail["full_text"] == "Hello Clippora. Testing API."
        assert len(detail["segments"]) == 2

        del_resp = client.delete(f"/api/videos/{video_id}/transcript")
        assert del_resp.status_code == 200, del_resp.text
        assert client.get(f"/api/videos/{video_id}/transcript").status_code == 404
        assert get_video_by_id(video_id) is not None
        assert (settings.videos_dir / f"{video_id}.mp4").exists()
        assert client.get(f"/api/videos/{video_id}").status_code == 200
        print("  [PASS] 202 submission, job completion, retrieve, delete, and video preservation verified")


def test_explicit_language_override_and_empty_transcript():
    print("\n--- 2. Testing Explicit Language Override & Empty Transcript ---")
    with isolated_api_client() as client:
        video_id = _seed_video(SAMPLE_WITH_AUDIO)
        fake_model = _make_fake_model(
            lambda: iter([FakeSegment(0.0, 1.0, " Hola.", -0.1, 0.01)]),
        )

        with patch("faster_whisper.WhisperModel", return_value=fake_model):
            resp = client.post(f"/api/videos/{video_id}/transcribe", json={"language": "es"})
            assert resp.status_code == 202, resp.text
            job = _wait_for_job(client, resp.json()["job_id"])
            assert job["status"] == "completed"
            assert fake_model.transcribe.call_args.kwargs["language"] == "es"

        empty_model = _make_fake_model(lambda: iter([]), language="en", language_probability=0.5, duration=1.5)
        get_whisper_model_manager().unload_model()
        with patch("faster_whisper.WhisperModel", return_value=empty_model):
            resp2 = client.post(f"/api/videos/{video_id}/transcribe", json={"language": None})
            assert resp2.status_code == 202, resp2.text
            job2 = _wait_for_job(client, resp2.json()["job_id"])
            assert job2["status"] == "completed"
            detail = client.get(f"/api/videos/{video_id}/transcript").json()
            assert detail["segment_count"] == 0
            assert detail["full_text"] == ""
        print("  [PASS] Explicit language override and empty transcript verified")


def test_error_cases_and_cleanup():
    print("\n--- 3. Testing Error Cases, Rollback & Temp Cleanup ---")
    with isolated_api_client() as client:
        assert client.post("/api/videos/unknown-id/transcribe").status_code == 404
        assert client.get("/api/videos/unknown-id/transcript").status_code == 404
        assert client.delete("/api/videos/unknown-id/transcript").status_code == 404

        missing_file_vid = _seed_video(fixture_path=None)
        assert client.post(f"/api/videos/{missing_file_vid}/transcribe").status_code == 404

        valid_vid = _seed_video(SAMPLE_WITH_AUDIO)
        assert client.post(f"/api/videos/{valid_vid}/transcribe", json={"language": "klingon"}).status_code == 400

        no_audio_vid = _seed_video(SAMPLE_NO_AUDIO)
        resp_no_audio = client.post(f"/api/videos/{no_audio_vid}/transcribe")
        assert resp_no_audio.status_code == 202
        job_no_audio = _wait_for_job(client, resp_no_audio.json()["job_id"])
        assert job_no_audio["status"] == "failed"
        assert "no audio stream" in job_no_audio["error_message"].lower()
        assert list(settings.audio_dir.glob("*.wav")) == []

        with patch("faster_whisper.WhisperModel", side_effect=RuntimeError("Download error C:\\secret\\model")):
            resp_init = client.post(f"/api/videos/{valid_vid}/transcribe")
            assert resp_init.status_code == 202
            job_init = _wait_for_job(client, resp_init.json()["job_id"])
            assert job_init["status"] == "failed"
            assert "C:\\secret" not in job_init["error_message"]
        assert list(settings.audio_dir.glob("*.wav")) == []

        failing_model = MagicMock()
        failing_model.transcribe.side_effect = RuntimeError("Decode failed /internal/path.wav")
        get_whisper_model_manager().unload_model()
        with patch("faster_whisper.WhisperModel", return_value=failing_model):
            resp_exec = client.post(f"/api/videos/{valid_vid}/transcribe")
            assert resp_exec.status_code == 202
            job_exec = _wait_for_job(client, resp_exec.json()["job_id"])
            assert job_exec["status"] == "failed"
            assert "/internal/path.wav" not in job_exec["error_message"]
        assert list(settings.audio_dir.glob("*.wav")) == []

        ok_model = _make_fake_model(lambda: iter([FakeSegment(0.0, 1.0, " Hi.", -0.1, 0.01)]))
        get_whisper_model_manager().unload_model()
        with patch("faster_whisper.WhisperModel", return_value=ok_model):
            with patch("app.services.transcription_worker.save_transcript", side_effect=sqlite3.OperationalError("disk full")):
                resp_db = client.post(f"/api/videos/{valid_vid}/transcribe")
                assert resp_db.status_code == 202
                job_db = _wait_for_job(client, resp_db.json()["job_id"])
                assert job_db["status"] == "failed"
        assert get_transcript_by_video_id(valid_vid) is None
        assert list(settings.audio_dir.glob("*.wav")) == []
        print("  [PASS] All async error cases, path sanitization, rollback, and cleanup verified")


def test_openapi_schema_registration():
    print("\n--- 4. Testing Swagger/OpenAPI Schema Registration ---")
    with isolated_api_client() as client:
        openapi = client.get("/openapi.json").json()
        paths = openapi.get("paths", {})
        assert "/api/videos/{video_id}/transcribe" in paths
        assert "/api/videos/{video_id}/transcript" in paths
        assert "/api/jobs/{job_id}" in paths
        assert "/api/jobs/{job_id}/cancel" in paths
        print("  [PASS] Transcription and job endpoints registered in OpenAPI schema")


def run_all_tests():
    print("==================================================")
    print("STARTING TRANSCRIPTION API ENDPOINTS TEST SUITE")
    print("==================================================")
    test_transcribe_auto_detect_retrieve_and_delete()
    test_explicit_language_override_and_empty_transcript()
    test_error_cases_and_cleanup()
    test_openapi_schema_registration()
    print("==================================================")
    print("ALL 4 TRANSCRIPTION API TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_tests()
