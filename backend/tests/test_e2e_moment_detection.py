import sqlite3
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.db.database import (
    get_transcript_with_segments,
    init_db,
    insert_video,
    save_transcript,
    update_video_metadata,
)
from app.services.moment_detection_pipeline import (
    detect_moments_for_video,
    detect_moments_from_segments,
)
from app.services.transcription.model_manager import get_whisper_model_manager


@contextmanager
def isolated_db():
    with tempfile.TemporaryDirectory() as tmp_dir:
        with patch.object(settings, "storage_dir", Path(tmp_dir)):
            init_db()
            yield


def _build_realistic_synthetic_segments():
    """Build synthetic timestamped segments covering diverse editorial & edge scenarios."""
    return [
        # 1. Educational explanation (0..22s)
        {
            "segment_index": 0,
            "start_time": 0.0,
            "end_time": 11.0,
            "text": " Here is why caching matters: step by step, let me explain how local lookups work.",
            "avg_log_probability": -0.15,
            "no_speech_probability": 0.02,
        },
        {
            "segment_index": 1,
            "start_time": 11.0,
            "end_time": 22.0,
            "text": " For example, storing parsed transcripts in SQLite avoids repeated work and that's why it scales.",
            "avg_log_probability": -0.18,
            "no_speech_probability": 0.03,
        },
        # Long pause (22..28s)
        # 2. Storytelling segment (28..52s)
        {
            "segment_index": 2,
            "start_time": 28.0,
            "end_time": 40.0,
            "text": " Years ago, when I deployed my first service, it crashed in ten minutes.",
            "avg_log_probability": -0.12,
            "no_speech_probability": 0.01,
        },
        {
            "segment_index": 3,
            "start_time": 40.0,
            "end_time": 52.0,
            "text": " Suddenly we noticed a memory leak, and it turned out to be an unclosed file handle.",
            "avg_log_probability": -0.14,
            "no_speech_probability": 0.02,
        },
        # 3. Surprising statement (52..72s)
        {
            "segment_index": 4,
            "start_time": 52.0,
            "end_time": 62.0,
            "text": " Nobody talks about this shocking detail: most bottlenecks are disk I/O, not CPU!",
            "avg_log_probability": -0.16,
            "no_speech_probability": 0.02,
        },
        {
            "segment_index": 5,
            "start_time": 62.0,
            "end_time": 72.0,
            "text": " You won't believe how much latency disappears once writes are batched.",
            "avg_log_probability": -0.19,
            "no_speech_probability": 0.04,
        },
        # 4. Strong opinion (72..94s)
        {
            "segment_index": 6,
            "start_time": 72.0,
            "end_time": 83.0,
            "text": " Unpopular opinion: stop doing premature microservices for small teams.",
            "avg_log_probability": -0.15,
            "no_speech_probability": 0.01,
        },
        {
            "segment_index": 7,
            "start_time": 83.0,
            "end_time": 94.0,
            "text": " However, keeping a modular monolith is completely underrated and solves real complexity.",
            "avg_log_probability": -0.17,
            "no_speech_probability": 0.02,
        },
        # 5. Mid-sentence / incomplete ending / neutral conversation (94..115s)
        {
            "segment_index": 8,
            "start_time": 94.0,
            "end_time": 104.0,
            "text": " and then we walked down the hallway to check the printer",
            "avg_log_probability": -0.25,
            "no_speech_probability": 0.1,
        },
        {
            "segment_index": 9,
            "start_time": 104.0,
            "end_time": 115.0,
            "text": " before heading back to the desk for lunch",
            "avg_log_probability": -0.28,
            "no_speech_probability": 0.12,
        },
    ]


def test_complete_e2e_pipeline_and_integrity():
    print("\n--- 1. Testing Complete 8-Step E2E Pipeline & Data Integrity ---")
    with isolated_db():
        vid = str(uuid.uuid4())
        insert_video(vid, "synthetic_talk.mp4", f"{vid}.mp4", 4096, "video/mp4", status="READY")
        update_video_metadata(vid, "COMPLETED", {"duration_seconds": 115.0})
        segs = _build_realistic_synthetic_segments()
        save_transcript(
            vid,
            {
                "language": "en",
                "language_probability": 0.98,
                "audio_duration": 115.0,
                "processing_duration": 0.5,
                "full_text": " ".join(s["text"].strip() for s in segs),
                "segments": segs,
            },
        )

        res1 = detect_moments_for_video(vid, requested_count=10)
        res2 = detect_moments_for_video(vid, requested_count=10)

        assert res1.requested_count == 10
        assert res1.actual_count >= 3
        assert res1.fulfilled is False  # Never pads with low-quality/artificial clips
        assert [c.start_time for c in res1.selected_candidates] == [
            c.start_time for c in res2.selected_candidates
        ]

        for c in res1.selected_candidates:
            assert 0.0 <= c.start_time < c.end_time <= 115.0
            assert settings.moment_min_duration_seconds <= c.duration <= settings.moment_max_duration_seconds
            assert c.engagement_score is not None and c.quality_score is not None
            assert c.context_score is not None
            assert "scoring" in c.detection_metadata
            assert "context_analysis" in c.detection_metadata
            assert "hook_metadata" in c.detection_metadata
            assert "boundary_optimization" in c.detection_metadata
            assert "ranking" in c.detection_metadata

        # Confirm saved transcript in DB was untouched
        saved_tr = get_transcript_with_segments(vid)
        assert saved_tr is not None and len(saved_tr["segments"]) == len(segs)
        assert saved_tr["segments"][0]["start_time"] == 0.0
        assert get_whisper_model_manager().is_loaded is False
        print(f"  [PASS] E2E pipeline selected {res1.actual_count} clips deterministically without loading AI models")


def test_requested_counts_and_shortfall_on_large_transcript():
    print("\n--- 2. Testing 10, 30, 50, 100 Clip Counts on Rich Synthetic Transcript ---")
    rich_segs = []
    t = 0.0
    for i in range(360):
        dur = 9.0
        rich_segs.append(
            {
                "segment_index": i,
                "start_time": t,
                "end_time": t + dur,
                "text": (
                    f"Here's why insight {i} matters! Because it solves real problems "
                    f"and that's why teams adopt it."
                ),
                "avg_log_probability": -0.15,
                "no_speech_probability": 0.02,
            }
        )
        t += dur

    for req in (10, 30, 50, 100):
        res = detect_moments_from_segments(
            "vid-rich",
            rich_segs,
            video_duration=t,
            requested_count=req,
        )
        assert res.requested_count == req
        assert res.actual_count == req
        assert res.fulfilled is True
        for c in res.selected_candidates:
            assert settings.moment_min_duration_seconds <= c.duration <= settings.moment_max_duration_seconds
            assert c.end_time <= t
    print("  [PASS] 10, 30, 50, and 100 requested counts verified")


def test_failures_and_edge_cases():
    print("\n--- 3. Testing Failure & Edge-Case Handling ---")
    with isolated_db():
        # Missing video
        try:
            detect_moments_for_video("missing-vid")
            assert False, "Expected LookupError"
        except LookupError:
            pass

        # Missing transcript
        vid = str(uuid.uuid4())
        insert_video(vid, "no_tr.mp4", f"{vid}.mp4", 100, "video/mp4")
        try:
            detect_moments_for_video(vid)
            assert False, "Expected LookupError"
        except LookupError:
            pass

        # Empty & too-short transcripts
        assert detect_moments_from_segments("v-empty", []).actual_count == 0
        assert detect_moments_from_segments(
            "v-short",
            [{"segment_index": 0, "start_time": 0.0, "end_time": 8.0, "text": "Too short."}],
        ).actual_count == 0

        # Invalid / reversed timestamps
        try:
            detect_moments_from_segments(
                "v-rev",
                [{"segment_index": 0, "start_time": 10.0, "end_time": 5.0, "text": "Reversed."}],
            )
            assert False, "Expected ValueError"
        except ValueError:
            pass

        # Database failure
        with patch("app.services.moment_detection_pipeline.get_video_by_id", side_effect=sqlite3.OperationalError("db locked")):
            try:
                detect_moments_for_video(vid)
                assert False, "Expected sqlite3.OperationalError"
            except sqlite3.OperationalError:
                pass
    print("  [PASS] All failure and edge-case scenarios handled cleanly")


def test_performance_measurements():
    print("\n--- 4. Recording Synthetic Pipeline Processing Time ---")
    for seg_count in (50, 200, 1000):
        segs = [
            {
                "segment_index": i,
                "start_time": i * 9.0,
                "end_time": (i + 1) * 9.0,
                "text": "Here's why this matters because clear examples help everyone learn faster.",
                "avg_log_probability": -0.15,
                "no_speech_probability": 0.02,
            }
            for i in range(seg_count)
        ]
        t0 = time.perf_counter()
        res = detect_moments_from_segments("vid-perf", segs, video_duration=seg_count * 9.0, requested_count=30)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        print(f"  [PERF] {seg_count} segments -> {elapsed_ms} ms (selected={res.actual_count})")
        assert elapsed_ms < 5000.0


def run_all_tests():
    print("==================================================")
    print("STARTING END-TO-END MOMENT DETECTION AUDIT (4.7)")
    print("==================================================")
    test_complete_e2e_pipeline_and_integrity()
    test_requested_counts_and_shortfall_on_large_transcript()
    test_failures_and_edge_cases()
    test_performance_measurements()
    print("==================================================")
    print("ALL 4 E2E MOMENT DETECTION AUDIT GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_tests()
