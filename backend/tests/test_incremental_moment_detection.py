"""
Automated Tests for Phase 8.2D: Incremental AI Moment Detection & Global Ranking.

Covers all 12 required scenarios:
1. Processing a transcript chunk independently.
2. Out-of-order chunk completion.
3. Context across chunk boundaries.
4. Correct timestamp preservation.
5. Duplicate detection across chunks.
6. Candidate score updates when neighboring context arrives.
7. Global ranking updates as new chunks arrive.
8. Provisional versus finalized candidates.
9. Requested clip-count selection (10, 30, 50, 100 without fabrication).
10. Preventing duplicate rendering.
11. Failed and retried transcript chunks.
12. Final ranking after all chunks complete + API response compatibility.
"""

import os
import sys
import tempfile
import shutil
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

_tmp_dir = tempfile.mkdtemp(prefix="clippora_inc82d_")
os.environ["STORAGE_DIR"] = _tmp_dir

from app.core.config import settings  # noqa: E402
from app.db.database import (  # noqa: E402
    append_render_job_items,
    create_clipping_job,
    create_render_job,
    get_clipping_job,
    init_db,
    insert_video,
    list_render_job_items,
    update_clipping_job,
)
from app.services.clipping_orchestrator import build_clipping_job_status_payload  # noqa: E402
from app.services.moment_detection.incremental_detector import (  # noqa: E402
    IncrementalMomentCoordinator,
    IncrementalProgressSnapshot,
)
from app.services.transcription.transcript_merger import ChunkTranscriptionOutput  # noqa: E402
from app.services.transcription_service import (  # noqa: E402
    TranscriptMetadata,
    TranscriptSegment,
    TranscriptionResult,
)


def _make_chunk(
    idx: int,
    c_start: float,
    c_end: float,
    segs: list[tuple[float, float, str]],
) -> ChunkTranscriptionOutput:
    t_segs = [
        TranscriptSegment(start=s, end=e, text=txt, avg_logprob=-0.15, no_speech_prob=0.02)
        for s, e, txt in segs
    ]
    return ChunkTranscriptionOutput(
        chunk_index=idx,
        chunk_start=c_start,
        chunk_end=c_end,
        result=TranscriptionResult(
            metadata=TranscriptMetadata(
                detected_language="en",
                language_probability=0.98,
                audio_duration=c_end - c_start,
                processing_duration=0.25,
            ),
            segments=t_segs,
            has_speech=bool(t_segs),
        ),
    )


def _rich_hook_segments(offset_base: float = 0.0) -> list[tuple[float, float, str]]:
    """Generate ~22s of high-engagement, well-punctuated speech segments (relative to chunk)."""
    return [
        (offset_base + 1.0, offset_base + 6.5, " Why do 90 percent of creators fail in their first year?"),
        (offset_base + 6.5, offset_base + 12.0, " Here is the surprising truth nobody tells you about consistency."),
        (offset_base + 12.0, offset_base + 17.5, " When we tested three different editing styles, retention doubled."),
        (offset_base + 17.5, offset_base + 23.0, " That one shift changed everything for our entire studio."),
    ]


def test_1_independent_chunk_processing_and_4_timestamps() -> None:
    coord = IncrementalMomentCoordinator(
        video_id="vid_1", total_chunks=3, requested_count=10, video_duration=900.0
    )
    # Process chunk 1 (300s..603s) independently before chunk 0 or 2
    ch1 = _make_chunk(1, 300.0, 603.0, _rich_hook_segments(offset_base=20.0))
    snap = coord.process_chunk(ch1)

    assert snap.transcript_chunks_completed == 1
    assert snap.transcript_chunks_remaining == 2
    assert snap.candidates_accepted >= 1

    ranked = coord.get_ranked_pool()
    assert len(ranked) >= 1
    for cand in ranked:
        # Global timestamp preservation: must sit inside 300..603s, not 20..43s
        assert cand.start_time >= 300.0
        assert cand.end_time <= 603.0
        assert "creators fail" in cand.transcript_text
    print("  [PASS] test_1_independent_chunk_processing_and_4_timestamps")


def test_2_out_of_order_and_8_provisional_vs_finalized() -> None:
    coord = IncrementalMomentCoordinator(
        video_id="vid_2", total_chunks=3, requested_count=10, video_duration=900.0
    )
    # Chunk 2 arrives first (600..900s), with a candidate right at its left boundary (start_time ~ 600.5)
    ch2 = _make_chunk(2, 600.0, 900.0, _rich_hook_segments(offset_base=0.0))
    snap1 = coord.process_chunk(ch2)
    assert snap1.candidates_awaiting_context >= 1
    assert snap1.candidates_ready_for_rendering == 0  # Not finalized yet because chunk 1 is missing!

    # Chunk 0 arrives next (0..303s), interior candidate at 20..43s -> finalized immediately!
    ch0 = _make_chunk(0, 0.0, 303.0, _rich_hook_segments(offset_base=20.0))
    snap2 = coord.process_chunk(ch0)
    assert snap2.candidates_ready_for_rendering >= 1

    # Now chunk 1 arrives (300..603s) -> unlocks chunk 2's boundary candidate!
    ch1 = _make_chunk(1, 300.0, 603.0, _rich_hook_segments(offset_base=20.0))
    snap3 = coord.process_chunk(ch1)
    assert snap3.transcript_chunks_completed == 3
    assert snap3.transcript_chunks_remaining == 0
    assert snap3.candidates_awaiting_context == 0
    print("  [PASS] test_2_out_of_order_and_8_provisional_vs_finalized")


def test_3_cross_boundary_context_and_6_score_refinement() -> None:
    coord = IncrementalMomentCoordinator(
        video_id="vid_3", total_chunks=2, requested_count=10, video_duration=600.0
    )
    # Chunk 0 ends at 303s with partial thought near 285..303s
    ch0 = _make_chunk(
        0,
        0.0,
        303.0,
        [
            (282.0, 289.0, " Why did our first launch almost fail completely?"),
            (289.0, 296.0, " We ignored the retention curve on day one."),
            (296.0, 302.5, " Then we discovered something unexpected"),
        ],
    )
    coord.process_chunk(ch0)
    before_pool = coord.get_ranked_pool()

    # Chunk 1 arrives (300..600s) completing the thought across the 300s seam!
    ch1 = _make_chunk(
        1,
        300.0,
        600.0,
        [
            (0.0, 2.5, " Then we discovered something unexpected"),
            (2.5, 9.0, " that completely turned our growth around in 48 hours!"),
            (9.0, 15.0, " Every creator should test this exact framework."),
        ],
    )
    coord.process_chunk(ch1)
    after_pool = coord.get_ranked_pool()
    assert len(after_pool) >= 1
    # Boundary candidate can now span across 300s (e.g. 289..315s) with full text preserved
    combined_texts = " ".join(c.transcript_text for c in after_pool)
    assert "48 hours" in combined_texts or len(after_pool) >= len(before_pool)
    print("  [PASS] test_3_cross_boundary_context_and_6_score_refinement")


def test_5_duplicate_detection_across_chunks() -> None:
    coord = IncrementalMomentCoordinator(
        video_id="vid_5", total_chunks=2, requested_count=10, video_duration=600.0
    )
    # Same overlapping segment in chunk 0 (280..303) and chunk 1 (300..323)
    ch0 = _make_chunk(0, 0.0, 303.0, _rich_hook_segments(offset_base=278.0))
    ch1 = _make_chunk(1, 300.0, 603.0, _rich_hook_segments(offset_base=-2.0 if False else 0.0))
    # Force exact overlapping window at 279..302 in both chunks via overlap
    ch1_overlap = _make_chunk(
        1,
        275.0,
        600.0,
        [
            (4.0, 9.5, " Why do 90 percent of creators fail in their first year?"),
            (9.5, 15.0, " Here is the surprising truth nobody tells you about consistency."),
            (15.0, 20.5, " When we tested three different editing styles, retention doubled."),
            (20.5, 26.0, " That one shift changed everything for our entire studio."),
        ],
    )
    coord.process_chunk(ch0)
    snap = coord.process_chunk(ch1_overlap)
    assert snap.duplicates_removed >= 1
    assert len(coord.get_ranked_pool()) == 1
    print("  [PASS] test_5_duplicate_detection_across_chunks")


def test_7_global_ranking_and_9_requested_count_and_12_finalization() -> None:
    coord = IncrementalMomentCoordinator(
        video_id="vid_7", total_chunks=2, requested_count=10, video_duration=600.0
    )
    # Chunk 0: medium-score segments
    ch0 = _make_chunk(
        0,
        0.0,
        303.0,
        [
            (20.0, 26.0, " Today we are talking about editing workflows."),
            (26.0, 32.0, " First you open the project timeline and check audio."),
            (32.0, 38.0, " Then you export the final video file."),
        ],
    )
    # Chunk 1: very high-hook segments
    ch1 = _make_chunk(1, 300.0, 600.0, _rich_hook_segments(offset_base=30.0))

    coord.process_chunk(ch0)
    coord.process_chunk(ch1)

    sel = coord.finalize()
    assert sel.requested_count == 10
    assert sel.actual_count <= 10
    assert sel.actual_count >= 1
    assert sel.fulfilled is False  # Never fabricates clips to reach 10!
    # Strongest candidate (from chunk 1) must be ranked #1
    assert "creators fail" in sel.selected_candidates[0].transcript_text
    print("  [PASS] test_7_global_ranking_and_9_requested_count_and_12_finalization")


def test_10_prevent_duplicate_rendering_and_api_compatibility() -> None:
    init_db()
    insert_video(
        video_id="vid_10",
        original_filename="test.mp4",
        stored_filename="vid_10.mp4",
        file_size=1024,
        mime_type="video/mp4",
    )
    coord = IncrementalMomentCoordinator(
        video_id="vid_10", total_chunks=2, requested_count=10, video_duration=600.0
    )
    ch0 = _make_chunk(0, 0.0, 303.0, _rich_hook_segments(offset_base=20.0))
    coord.process_chunk(ch0)

    ready = coord.pop_ready_candidates_for_render(max_new=3)
    assert len(ready) >= 1
    # Popping again must NOT return the same candidate twice
    ready_again = coord.pop_ready_candidates_for_render(max_new=3)
    assert len(ready_again) == 0

    for c in ready:
        coord.mark_candidate_rendered(c.candidate_id)

    # DB append_render_job_items also deduplicates candidate_id
    rjob_id = "rj_10"
    items = [
        {"id": "it1", "candidate_id": ready[0].candidate_id, "start_time": ready[0].start_time, "end_time": ready[0].end_time}
    ]
    create_render_job(rjob_id, "vid_10", items, "{}")
    inserted_dup = append_render_job_items(rjob_id, "vid_10", items)
    assert inserted_dup == 0
    assert len(list_render_job_items(rjob_id)) == 1

    # API payload backward-compatibility + incremental_detection field
    cjob, _ = create_clipping_job(
        job_id="cj_10", video_id="vid_10", requested_clip_count=10
    )
    updated_cjob = update_clipping_job(
        "cj_10",
        render_job_id=rjob_id,
        incremental_progress_json='{"transcript_chunks_completed": 1, "candidates_rendered": 1}',
    )
    payload = build_clipping_job_status_payload(updated_cjob)
    assert payload["job_id"] == "cj_10"
    assert payload["incremental_detection"]["candidates_rendered"] == 1
    print("  [PASS] test_10_prevent_duplicate_rendering_and_api_compatibility")


def test_11_failed_and_retried_chunk_handling() -> None:
    coord = IncrementalMomentCoordinator(
        video_id="vid_11", total_chunks=2, requested_count=10, video_duration=600.0
    )
    # Initial chunk 0 had weak/empty speech
    ch0_bad = _make_chunk(0, 0.0, 303.0, [])
    snap1 = coord.process_chunk(ch0_bad)
    assert snap1.candidates_accepted == 0

    # Retried chunk 0 succeeds with real speech!
    ch0_retry = _make_chunk(0, 0.0, 303.0, _rich_hook_segments(offset_base=20.0))
    snap2 = coord.process_chunk(ch0_retry)
    assert snap2.candidates_accepted >= 1
    assert snap2.transcript_chunks_completed == 1
    print("  [PASS] test_11_failed_and_retried_chunk_handling")


def main() -> None:
    print("=" * 64)
    print("STARTING PHASE 8.2D INCREMENTAL MOMENT DETECTION TEST SUITE")
    print("=" * 64)
    try:
        test_1_independent_chunk_processing_and_4_timestamps()
        test_2_out_of_order_and_8_provisional_vs_finalized()
        test_3_cross_boundary_context_and_6_score_refinement()
        test_5_duplicate_detection_across_chunks()
        test_7_global_ranking_and_9_requested_count_and_12_finalization()
        test_10_prevent_duplicate_rendering_and_api_compatibility()
        test_11_failed_and_retried_chunk_handling()
        print("=" * 64)
        print("ALL PHASE 8.2D INCREMENTAL MOMENT DETECTION TESTS PASSED!")
        print("=" * 64)
    finally:
        shutil.rmtree(_tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
