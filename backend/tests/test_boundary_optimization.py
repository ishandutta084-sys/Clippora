import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.services.boundary_optimization_service import (
    DeterministicBoundarySelector,
    optimize_candidate_boundaries,
)
from app.services.moment_detection import HookType, MomentCandidate


def _cand(
    start: float,
    end: float,
    text: str,
    hook_text: str | None = None,
    eng: float = 75.0,
    qual: float = 80.0,
    ctx: float = 70.0,
    hook_score: float = 60.0,
) -> MomentCandidate:
    return MomentCandidate(
        video_id="vid-opt-test",
        start_time=start,
        end_time=end,
        duration=round(end - start, 6),
        transcript_text=text,
        hook_text=hook_text,
        hook_type=HookType.QUESTION if hook_text else HookType.UNKNOWN,
        hook_score=hook_score if hook_text else None,
        context_score=ctx,
        engagement_score=eng,
        quality_score=qual,
    )


def test_boundary_improvement_and_text_sync():
    print("\n--- 1. Testing Boundary Improvement, Hook Preservation & Text Sync ---")
    segments = [
        {"segment_index": 0, "start_time": 0.0, "end_time": 5.0, "text": "Why do builds fail?"},
        {"segment_index": 1, "start_time": 5.0, "end_time": 12.0, "text": "Because caches go stale"},
        {"segment_index": 2, "start_time": 12.0, "end_time": 21.0, "text": "and dependencies drift over time."},
        {"segment_index": 3, "start_time": 21.0, "end_time": 29.0, "text": "Pinning versions solves this."},
    ]
    # Original candidate starts mid-sentence at 5.0 and ends at 21.0 (16s), missing the hook at 0.0..5.0
    cand = _cand(
        5.0,
        21.0,
        "Because caches go stale and dependencies drift over time.",
        hook_text="Why do builds fail?",
    )
    opt = optimize_candidate_boundaries(cand, segments, video_duration=30.0)
    bo = opt.detection_metadata["boundary_optimization"]

    assert bo["optimization_succeeded"] is True
    assert bo["is_suitable"] is True
    assert bo["boundaries_changed"] is True
    assert bo["original_start_time"] == 5.0 and bo["original_end_time"] == 21.0
    assert opt.start_time == 0.0
    assert opt.end_time in (21.0, 29.0)
    assert settings.moment_min_duration_seconds <= opt.duration <= settings.moment_max_duration_seconds
    assert "Why do builds fail?" in opt.transcript_text
    # Existing scores preserved
    assert opt.engagement_score == 75.0
    assert opt.quality_score == 80.0
    assert opt.context_score == 70.0
    assert opt.hook_score == 60.0
    print(f"  [PASS] Boundaries improved from (5.0, 21.0) -> ({opt.start_time}, {opt.end_time})")


def test_already_good_boundaries_and_determinism():
    print("\n--- 2. Testing Already-Good Boundaries & Deterministic Repeatability ---")
    segments = [
        {"segment_index": 0, "start_time": 0.0, "end_time": 9.0, "text": "Here is the key idea."},
        {"segment_index": 1, "start_time": 9.0, "end_time": 19.0, "text": "Always test edge cases first."},
        {"segment_index": 2, "start_time": 19.0, "end_time": 28.0, "text": "That prevents silent bugs."},
    ]
    cand = _cand(0.0, 19.0, "Here is the key idea. Always test edge cases first.", hook_text="Here is the key idea.")
    selector = DeterministicBoundarySelector(transcript_segments=segments, video_duration=30.0)

    r1 = selector.refine_boundaries([cand])[0]
    r2 = selector.refine_boundaries([cand])[0]

    assert r1.start_time == r2.start_time == 0.0
    assert r1.end_time == r2.end_time == 19.0
    assert r1.detection_metadata["boundary_optimization"]["boundaries_changed"] is False
    print("  [PASS] Good boundaries retained and deterministic across repeated runs")


def test_unsuitable_too_short_too_long_and_video_duration():
    print("\n--- 3. Testing Too Short, Too Long & Video Duration Enforcement ---")
    # Single 40s segment (> 30s max)
    long_segs = [{"segment_index": 0, "start_time": 0.0, "end_time": 40.0, "text": "One very long segment."}]
    long_cand = _cand(0.0, 40.0, "One very long segment.")
    opt_long = optimize_candidate_boundaries(long_cand, long_segs, video_duration=40.0)
    assert opt_long.detection_metadata["boundary_optimization"]["optimization_succeeded"] is False
    assert opt_long.detection_metadata["boundary_optimization"]["is_suitable"] is False

    # Short 8s total transcript (< 15s min)
    short_segs = [{"segment_index": 0, "start_time": 0.0, "end_time": 8.0, "text": "Too short."}]
    short_cand = _cand(0.0, 8.0, "Too short.")
    opt_short = optimize_candidate_boundaries(short_cand, short_segs, video_duration=8.0)
    assert opt_short.detection_metadata["boundary_optimization"]["is_suitable"] is False

    # Video duration cap prevents expanding past video end
    cap_segs = [
        {"segment_index": 0, "start_time": 0.0, "end_time": 16.0, "text": "First part."},
        {"segment_index": 1, "start_time": 16.0, "end_time": 25.0, "text": "Second part."},
    ]
    cap_cand = _cand(0.0, 16.0, "First part.")
    opt_cap = optimize_candidate_boundaries(cap_cand, cap_segs, video_duration=18.0)
    assert opt_cap.end_time <= 18.0
    print("  [PASS] Too-short, too-long, and video_duration bounds enforced")


def test_missing_and_invalid_segments():
    print("\n--- 4. Testing Missing & Invalid Transcript Segments ---")
    cand = _cand(0.0, 18.0, "Valid existing candidate.")
    opt_missing = optimize_candidate_boundaries(cand, None)
    assert opt_missing.detection_metadata["boundary_optimization"]["optimization_succeeded"] is False
    assert opt_missing.detection_metadata["boundary_optimization"]["is_suitable"] is True
    assert opt_missing.start_time == 0.0 and opt_missing.end_time == 18.0

    bad_segs = [{"segment_index": 0, "start_time": 10.0, "end_time": 5.0, "text": "Reversed."}]
    opt_bad = optimize_candidate_boundaries(cand, bad_segs)
    assert opt_bad.detection_metadata["boundary_optimization"]["optimization_succeeded"] is False
    assert opt_bad.detection_metadata["boundary_optimization"]["is_suitable"] is False
    print("  [PASS] Missing and invalid segments handled gracefully")


def run_all_tests():
    print("==================================================")
    print("STARTING BOUNDARY OPTIMIZATION TESTS (TASK 4.5)")
    print("==================================================")
    test_boundary_improvement_and_text_sync()
    test_already_good_boundaries_and_determinism()
    test_unsuitable_too_short_too_long_and_video_duration()
    test_missing_and_invalid_segments()
    print("==================================================")
    print("ALL 4 BOUNDARY OPTIMIZATION TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_tests()
