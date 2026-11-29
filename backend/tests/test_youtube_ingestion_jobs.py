import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
import sys

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.api.routes.videos import YouTubeIngestRequest, submit_youtube_ingestion_job
from app.core.config import settings
from app.db.database import (
    create_clipping_job,
    create_youtube_ingestion_job,
    get_youtube_ingestion_job,
    init_db,
    insert_video,
    recover_stale_youtube_ingestion_jobs,
    retry_youtube_ingestion_job,
    update_youtube_ingestion_job,
)
from app.services.youtube_ingestion_worker import YouTubeIngestionWorker
from app.services.workers import LocalWorkerDispatcher
from app.services.youtube_service import DownloadCancelledError, download_youtube_video
from fastapi.testclient import TestClient
from fastapi import HTTPException
from app.main import app


class YouTubeIngestionJobTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory(prefix="clippora_youtube_jobs_")
        self.storage_patch = patch.object(settings, "storage_dir", Path(self.temp_dir.name))
        self.storage_patch.start()
        init_db()

    def tearDown(self):
        self.storage_patch.stop()
        self.temp_dir.cleanup()

    def test_duplicate_url_reuses_persistent_job_and_clip_selection(self):
        first, created = create_youtube_ingestion_job(
            job_id="job-first",
            canonical_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            video_id="video-first",
        )
        repeated, repeated_created = create_youtube_ingestion_job(
            job_id="job-second",
            canonical_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            video_id="video-second",
            requested_clip_count=10,
        )

        self.assertTrue(created)
        self.assertFalse(repeated_created)
        self.assertEqual(first["id"], repeated["id"])
        self.assertEqual(repeated["requested_clip_count"], 10)
        self.assertEqual(repeated["auto_start_clipping"], 1)

    def test_download_progress_and_restart_recovery(self):
        job, _ = create_youtube_ingestion_job(
            job_id="job-recover",
            canonical_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            video_id="video-recover",
        )
        update_youtube_ingestion_job(
            job["id"],
            status="downloading",
            downloaded_bytes=500,
            total_bytes=1000,
            status_message="Downloading YouTube video.",
        )

        self.assertEqual(recover_stale_youtube_ingestion_jobs(), 1)
        recovered = get_youtube_ingestion_job(job["id"])
        self.assertEqual(recovered["status"], "queued")
        self.assertIsNone(recovered["downloaded_bytes"])
        self.assertIsNone(recovered["total_bytes"])

    def test_downloader_reports_only_progress_with_a_known_total(self):
        target = Path(self.temp_dir.name) / "download.mp4"
        progress = []
        with patch("yt_dlp.YoutubeDL") as youtube_dl:
            instance = MagicMock()
            youtube_dl.return_value.__enter__.return_value = instance
            instance.extract_info.return_value = {
                "title": "Sample",
                "duration": 30,
                "filesize": 100,
            }

            def download(_urls):
                hook = youtube_dl.call_args_list[-1].args[0]["progress_hooks"][0]
                hook({"status": "downloading", "downloaded_bytes": 10})
                hook(
                    {
                        "status": "downloading",
                        "downloaded_bytes": 25,
                        "total_bytes": 100,
                    }
                )
                target.write_bytes(b"sample-video")

            instance.download.side_effect = download
            download_youtube_video(
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                target,
                progress_callback=lambda downloaded, total: progress.append(
                    (downloaded, total)
                ),
            )
        self.assertEqual(progress, [(25, 100)])

    def test_downloader_honors_cancellation_before_metadata_download(self):
        cancel_event = threading.Event()
        cancel_event.set()
        target = Path(self.temp_dir.name) / "cancelled.mp4"
        with self.assertRaises(DownloadCancelledError):
            download_youtube_video(
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                target,
                cancel_event=cancel_event,
            )
        self.assertFalse(target.exists())

    def test_failed_job_can_be_retried_without_creating_a_second_job(self):
        job, _ = create_youtube_ingestion_job(
            job_id="job-retry",
            canonical_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            video_id="video-retry",
        )
        update_youtube_ingestion_job(
            job["id"],
            status="failed",
            error_message="Video is unavailable.",
            set_completed=True,
        )

        retried = retry_youtube_ingestion_job(job["id"])
        self.assertEqual(retried["id"], job["id"])
        self.assertEqual(retried["status"], "queued")
        self.assertIsNone(retried["error_message"])

    def test_submission_validates_then_returns_queued_job_and_dispatches(self):
        with patch("app.services.workers.get_worker_dispatcher") as get_dispatcher:
            dispatcher = get_dispatcher.return_value
            response = submit_youtube_ingestion_job(
                YouTubeIngestRequest(
                    url="https://youtu.be/dQw4w9WgXcQ",
                    confirm_rights=True,
                    requested_clip_count=10,
                )
            )

        self.assertEqual(response["status"], "QUEUED")
        self.assertIsNotNone(response["job_id"])
        dispatcher.dispatch_youtube_ingestion_job.assert_called_once_with(
            response["job_id"]
        )

    def test_invalid_url_is_rejected_before_job_creation(self):
        with patch("app.services.workers.get_worker_dispatcher") as get_dispatcher:
            with self.assertRaises(HTTPException) as raised:
                submit_youtube_ingestion_job(
                    YouTubeIngestRequest(
                        url="https://example.com/watch?v=dQw4w9WgXcQ",
                        confirm_rights=True,
                    )
                )
        self.assertEqual(raised.exception.status_code, 400)
        get_dispatcher.assert_not_called()

    def test_both_http_paths_accept_immediately_and_reuse_the_same_job(self):
        dispatcher = MagicMock()
        with patch("app.main.get_worker_dispatcher", return_value=dispatcher), patch(
            "app.services.workers.get_worker_dispatcher", return_value=dispatcher
        ):
            with TestClient(app) as client:
                first = client.post(
                    "/api/videos/youtube",
                    json={
                        "url": "https://youtu.be/dQw4w9WgXcQ",
                        "confirm_rights": True,
                    },
                )
                self.assertEqual(first.status_code, 202)
                first_job_id = first.json()["job_id"]
                self.assertEqual(first.json()["status"], "QUEUED")

                second = client.post(
                    "/api/clipping-jobs/youtube",
                    json={
                        "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                        "confirm_rights": True,
                        "requested_clip_count": 10,
                    },
                )
                self.assertEqual(second.status_code, 202)
                self.assertEqual(second.json()["job_id"], first_job_id)
                self.assertEqual(second.json()["requested_clip_count"], 10)

                status_response = client.get(
                    f"/api/videos/youtube/jobs/{first_job_id}"
                )
                self.assertEqual(status_response.status_code, 200)
                self.assertEqual(status_response.json()["status"], "QUEUED")
                self.assertEqual(
                    dispatcher.dispatch_youtube_ingestion_job.call_count,
                    2,
                )

    def test_ingestion_worker_starts_clipping_after_video_is_ready(self):
        job, _ = create_youtube_ingestion_job(
            job_id="job-auto-clip",
            canonical_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            video_id="video-auto-clip",
            requested_clip_count=10,
        )

        def finish_ingestion(**kwargs):
            insert_video(
                video_id=kwargs["video_id"],
                original_filename="Sample.mp4",
                stored_filename=f'{kwargs["video_id"]}.mp4',
                file_size=100,
                mime_type="video/mp4",
            )
            return {"status": "SUCCESS"}

        def submit_clipping(video_id, requested_clip_count):
            clipping_job, _ = create_clipping_job(
                job_id="clip-auto",
                video_id=video_id,
                requested_clip_count=requested_clip_count,
            )
            return clipping_job

        worker = YouTubeIngestionWorker()
        with patch(
            "app.services.youtube_ingestion_worker.perform_youtube_ingestion",
            side_effect=finish_ingestion,
        ), patch(
            "app.services.clipping_orchestrator.submit_clipping_job_for_video",
            side_effect=submit_clipping,
        ):
            worker._execute_job(job["id"], threading.Event())

        finished = get_youtube_ingestion_job(job["id"])
        self.assertEqual(finished["status"], "ingested")
        self.assertEqual(finished["clipping_job_id"], "clip-auto")

    def test_worker_deduplicates_concurrent_dispatches_for_one_job(self):
        job, _ = create_youtube_ingestion_job(
            job_id="job-single-download",
            canonical_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            video_id="video-single-download",
        )
        started = threading.Event()
        release = threading.Event()

        def finish_ingestion(**kwargs):
            started.set()
            if not release.wait(timeout=5):
                raise TimeoutError("Test download was not released.")
            insert_video(
                video_id=kwargs["video_id"],
                original_filename="Sample.mp4",
                stored_filename=f'{kwargs["video_id"]}.mp4',
                file_size=100,
                mime_type="video/mp4",
            )
            return {"status": "SUCCESS"}

        worker = YouTubeIngestionWorker()
        worker.start()
        try:
            with patch(
                "app.services.youtube_ingestion_worker.perform_youtube_ingestion",
                side_effect=finish_ingestion,
            ) as perform:
                first = worker.submit_job(job["id"])
                self.assertTrue(started.wait(timeout=5))
                second = worker.submit_job(job["id"])
                self.assertIs(first, second)
                release.set()
                first.result(timeout=5)
                self.assertEqual(perform.call_count, 1)
                self.assertEqual(
                    get_youtube_ingestion_job(job["id"])["status"],
                    "ingested",
                )
        finally:
            release.set()
            worker.shutdown(wait=True)

    def test_local_dispatcher_starts_and_stops_ingestion_worker(self):
        dispatcher = LocalWorkerDispatcher()
        dispatcher.start()
        try:
            self.assertTrue(dispatcher.is_running())
            self.assertTrue(dispatcher.is_running("youtube_ingestion"))
        finally:
            dispatcher.shutdown(wait=True)
        self.assertFalse(dispatcher.is_running())


if __name__ == "__main__":
    unittest.main()
