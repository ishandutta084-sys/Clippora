import ctypes
import ctypes.wintypes
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.db.database import get_video_by_id, init_db
from app.main import app
from app.services.transcription.model_manager import get_whisper_model_manager
from app.services.transcription_worker import get_transcription_worker


class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.wintypes.DWORD),
        ("PageFaultCount", ctypes.wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def get_process_memory_mb() -> tuple[float, float]:
    """Return (current_rss_mb, peak_rss_mb) on Windows."""
    counters = _PROCESS_MEMORY_COUNTERS()
    counters.cb = ctypes.sizeof(counters)
    handle = ctypes.windll.kernel32.GetCurrentProcess()
    if ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
        return (
            round(counters.WorkingSetSize / (1024 * 1024), 2),
            round(counters.PeakWorkingSetSize / (1024 * 1024), 2),
        )
    return 0.0, 0.0


def generate_local_speech_mp4(output_mp4: Path) -> None:
    """Generate a small local 320x240 MP4 with synthesized English speech using Windows SAPI + FFmpeg."""
    wav_path = output_mp4.with_suffix(".wav")
    ps_script = (
        "Add-Type -AssemblyName System.Speech; "
        "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$synth.Rate = 0; "
        f"$synth.SetOutputToWaveFile('{str(wav_path)}'); "
        "$synth.Speak('Hello Clippora. Local transcription verification.'); "
        "$synth.Dispose();"
    )
    proc_tts = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=30,
        shell=False,
    )
    assert proc_tts.returncode == 0, f"Speech synthesis failed: {proc_tts.stderr}"
    assert wav_path.exists() and wav_path.stat().st_size > 0

    proc_mux = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-v", "error",
            "-f", "lavfi",
            "-i", "color=c=black:s=320x240:r=15",
            "-i", str(wav_path),
            "-c:v", "libx264",
            "-tune", "stillimage",
            "-c:a", "aac",
            "-b:a", "64k",
            "-shortest",
            "-movflags", "+faststart",
            str(output_mp4),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        shell=False,
    )
    wav_path.unlink(missing_ok=True)
    assert proc_mux.returncode == 0, f"FFmpeg mux failed: {proc_mux.stderr}"
    assert output_mp4.exists() and output_mp4.stat().st_size > 0


@contextmanager
def isolated_e2e_client():
    """Run TestClient with isolated storage/DB while allowing model cache in storage/models."""
    get_whisper_model_manager().unload_model()
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_storage = Path(tmp_dir)
        with patch.object(settings, "storage_dir", tmp_storage):
            settings.init_storage()
            init_db()
            with TestClient(app) as client:
                yield client
    get_whisper_model_manager().unload_model()


def run_real_e2e_verification():
    print("==================================================")
    print("STARTING REAL END-TO-END TRANSCRIPTION PIPELINE AUDIT")
    print("==================================================")

    with tempfile.TemporaryDirectory() as media_dir:
        sample_mp4 = Path(media_dir) / "local_speech_sample.mp4"
        generate_local_speech_mp4(sample_mp4)
        print(f"  Generated local speech MP4: {sample_mp4.stat().st_size} bytes")

        with isolated_e2e_client() as client:
            manager = get_whisper_model_manager()
            worker = get_transcription_worker()
            assert worker.is_running is True, "Worker must be running after lifespan startup"
            assert manager.is_loaded is False, "Whisper model must NOT load at startup"

            rss_before, _ = get_process_memory_mb()

            # 1. Upload video
            with open(sample_mp4, "rb") as f:
                upload_resp = client.post(
                    "/api/videos/upload",
                    files={"file": ("local_speech_sample.mp4", f, "video/mp4")},
                )
            assert upload_resp.status_code == 201, upload_resp.text
            video_id = upload_resp.json()["video_id"]
            print(f"  [PASS] 1. Uploaded video {video_id} (201 Created)")

            # 2. Submit transcription job
            sub_resp = client.post(f"/api/videos/{video_id}/transcribe")
            assert sub_resp.status_code == 202, sub_resp.text
            sub_data = sub_resp.json()
            job_id = sub_data["job_id"]
            assert sub_data["video_id"] == video_id
            assert sub_data["status"] in ("queued", "processing")
            assert sub_data["status_url"] == f"/api/jobs/{job_id}"
            print(f"  [PASS] 2. Submitted job {job_id} (202 Accepted)")

            # 3. Poll job until completion (real Faster-Whisper small CPU INT8)
            seen_states = set()
            deadline = time.time() + 180.0
            final_job = None
            while time.time() < deadline:
                job_resp = client.get(f"/api/jobs/{job_id}")
                assert job_resp.status_code == 200
                job_data = job_resp.json()
                seen_states.add((job_data["status"], job_data["current_stage"]))
                if job_data["status"] in ("completed", "failed", "cancelled"):
                    final_job = job_data
                    break
                time.sleep(0.2)

            assert final_job is not None, "Real transcription job timed out"
            assert final_job["status"] == "completed", f"Job failed: {final_job}"
            assert final_job["progress"] == 100
            assert final_job["transcript_id"] is not None
            assert manager.is_loaded is True, "Model must be loaded after real transcription"
            rss_after, peak_rss = get_process_memory_mb()
            print(
                f"  [PASS] 3. Real Faster-Whisper ({settings.whisper_model_size}, "
                f"{settings.whisper_device}, {settings.whisper_compute_type}) completed. "
                f"RSS before={rss_before} MB, after={rss_after} MB, peak={peak_rss} MB"
            )

            # 4. Retrieve saved transcript & verify text/timestamps
            tr_resp = client.get(f"/api/videos/{video_id}/transcript")
            assert tr_resp.status_code == 200, tr_resp.text
            tr_data = tr_resp.json()
            assert tr_data["segment_count"] >= 1, "Expected >= 1 recognized speech segment"
            assert tr_data["segments"][0]["start_time"] >= 0.0
            assert tr_data["segments"][0]["end_time"] > tr_data["segments"][0]["start_time"]
            assert tr_data["full_text"].strip() != ""
            print(
                f"  [PASS] 4. Retrieved transcript (lang={tr_data['language']}, "
                f"prob={tr_data['language_probability']:.2f}, "
                f"proc={tr_data['processing_duration']}s, "
                f"text={tr_data['full_text']!r})"
            )

            # 5. Re-transcription reuses loaded model & replaces transcript
            cached_model_ref = manager._model
            sub2 = client.post(f"/api/videos/{video_id}/transcribe", json={"language": "en"})
            assert sub2.status_code == 202
            job2_id = sub2.json()["job_id"]
            while time.time() < deadline:
                j2 = client.get(f"/api/jobs/{job2_id}").json()
                if j2["status"] in ("completed", "failed", "cancelled"):
                    assert j2["status"] == "completed", j2
                    break
                time.sleep(0.1)
            assert manager._model is cached_model_ref, "Model instance must be reused across jobs"
            print("  [PASS] 5. Model instance reuse and re-transcription verified")

            # 6. Delete transcript & verify original video remains intact
            del_resp = client.delete(f"/api/videos/{video_id}/transcript")
            assert del_resp.status_code == 200
            assert client.get(f"/api/videos/{video_id}/transcript").status_code == 404
            assert get_video_by_id(video_id) is not None
            assert client.get(f"/api/videos/{video_id}").status_code == 200
            assert (settings.videos_dir / f"{video_id}.mp4").exists()
            assert list(settings.audio_dir.glob("*.wav")) == []
            print("  [PASS] 6. Transcript deleted, video intact, temp audio cleaned up")

    print("==================================================")
    print("REAL END-TO-END TRANSCRIPTION AUDIT PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_real_e2e_verification()
