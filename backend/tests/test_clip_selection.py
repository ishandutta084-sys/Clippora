import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.clip_selection_service import select_final_clips
from app.services.moment_detection import MomentCandidate, MomentCategory


def _make_cand(
    idx: int,
    start: float,
    end: float,
    eng: float | None = 70.0,
    qual: float | None = 75.0,
    ctx: float | None = 80.0,
    hook: float | None = 60.0,
    boundary: float | None = 85.0,
    cat: MomentCategory = MomentCategory.UNKNOWN,
    suitable: bool = True,
) -> MomentCandidate:
    meta = {}
    if boundary is not None or not suitable:
        meta["boundary_optimization"] = {
            "boundary_quality_score": boundary if boundary is not None else 0.0,
            "is_suitable": suitable,
        }
    return MomentCandidate(
        candidate_id=f"cand-{idx}",
        video_id="vid-sel-test",
        start_time=start,
        end_time=end,
        duration=round(end - start, 6),
        transcript_text=f"Clip {idx} spoken transcript content.",
        category=cat,
        engagement_score=eng,
        quality_score=qual,
        context_score=ctx,
        hook_score=hook,
        detection_metadata=meta,
    )


def test_requested_counts_10_30_50_100_and_shortfall():
    print("\n--- 1. Testing 10, 30, 50, 100 Requested Counts & Shortfall/Zero ---")
    pool_120 = [
        _make_cand(i, i * 25.0, i * 25.0 + 20.0, eng=60.0 + (i % 35), qual=70.0 + (i % 25))
        for i in range(120)
    ]

    for req in (10, 30, 50, 100):
        res = select_final_clips(pool_120, requested_count=req)
        assert res.requested_count == req
        assert res.actual_count == req
        assert res.fulfilled is True
        assert len(res.selected_candidates) == req
        for c in res.selected_candidates:
            r_score = c.detection_metadata["ranking"]["ranking_score"]
            assert 0.0 <= r_score <= 100.0

    # Fewer eligible than requested (never fabricates clips)
    res_short = select_final_clips(pool_120[:4], requested_count=10)
    assert res_short.requested_count == 10
    assert res_short.actual_count == 4
    assert res_short.fulfilled is False

    # Zero eligible
    low_pool = [_make_cand(0, 0.0, 20.0, qual=20.0)]
    res_zero = select_final_clips(low_pool, requested_count=10)
    assert res_zero.actual_count == 0
    assert res_zero.fulfilled is False
    assert res_zero.rejected_counts["low_quality"] == 1

    # Invalid requested count rejected
    try:
        select_final_clips(pool_120, requested_count=15)
        assert False, "Expected ValueError for unsupported requested_count"
    except ValueError:
        pass
    print("  [PASS] Requested counts (10, 30, 50, 100), shortfall, and zero-eligible verified")


def test_eligibility_filtering_and_rejection_reasons():
    print("\n--- 2. Testing Eligibility Filtering & Rejection Reasons ---")
    cands = [
        _make_cand(1, 0.0, 10.0),  # duration < 15s -> duration_out_of_range
        _make_cand(2, 20.0, 40.0, qual=30.0),  # low_quality
        _make_cand(3, 50.0, 70.0, ctx=20.0),  # insufficient_context
        _make_cand(4, 80.0, 100.0, suitable=False),  # unsuitable_boundary
        _make_cand(5, 110.0, 130.0, eng=80.0, qual=85.0),  # eligible
    ]
    # Also test invalid duration mismatch via model_construct
    bad_ts = MomentCandidate.model_construct(
        candidate_id="bad-ts",
        video_id="vid-sel-test",
        start_time=200.0,
        end_time=220.0,
        duration=5.0,  # mismatch
        transcript_text="Invalid duration",
        category=MomentCategory.UNKNOWN,
        engagement_score=80.0,
        quality_score=80.0,
        detection_metadata={},
    )
    res = select_final_clips([*cands, bad_ts], requested_count=10)
    assert res.actual_count == 1
    assert res.selected_candidates[0].candidate_id == "cand-5"
    assert res.rejected_counts["duration_out_of_range"] == 1
    assert res.rejected_counts["low_quality"] == 1
    assert res.rejected_counts["insufficient_context"] == 1
    assert res.rejected_counts["unsuitable_boundary"] == 1
    assert res.rejected_counts["invalid_timestamps"] == 1
    print("  [PASS] All eligibility filters and rejection reason counts verified")


def test_duplicate_and_overlap_filtering():
    print("\n--- 3. Testing Exact Duplicate, High-Overlap & Nearby Distinct Clips ---")
    best = _make_cand(1, 0.0, 20.0, eng=90.0, qual=90.0)
    exact_dup = _make_cand(2, 0.0, 20.0, eng=70.0, qual=70.0)
    high_overlap = _make_cand(3, 2.0, 22.0, eng=60.0, qual=65.0)  # 18/20 = 0.9 > 0.5
    nearby_distinct = _make_cand(4, 15.0, 35.0, eng=80.0, qual=80.0)  # 5/20 = 0.25 <= 0.5

    res = select_final_clips([exact_dup, high_overlap, best, nearby_distinct], requested_count=10)
    selected_ids = [c.candidate_id for c in res.selected_candidates]
    assert selected_ids == ["cand-1", "cand-4"]
    assert res.rejected_counts["exact_duplicate"] == 1
    assert res.rejected_counts["high_overlap"] == 1
    print("  [PASS] Duplicate, high-overlap, and nearby-distinct filtering verified")


def test_missing_scores_diversity_and_determinism():
    print("\n--- 4. Testing Missing Optional Scores, Diversity & Determinism ---")
    # Missing optional hook and boundary scores still rank cleanly
    no_opt = _make_cand(1, 0.0, 20.0, eng=80.0, qual=80.0, ctx=None, hook=None, boundary=None)
    # Two equally scored storytelling vs educational clips
    s1 = _make_cand(2, 30.0, 50.0, eng=75.0, qual=75.0, cat=MomentCategory.STORYTELLING)
    s2 = _make_cand(3, 60.0, 80.0, eng=75.0, qual=75.0, cat=MomentCategory.STORYTELLING)
    e1 = _make_cand(4, 90.0, 110.0, eng=75.0, qual=75.0, cat=MomentCategory.EDUCATIONAL)

    r1 = select_final_clips([no_opt, s1, s2, e1], requested_count=10)
    r2 = select_final_clips([no_opt, s1, s2, e1], requested_count=10)

    assert [c.candidate_id for c in r1.selected_candidates] == [
        c.candidate_id for c in r2.selected_candidates
    ]
    # Original component scores and candidate_ids preserved
    assert r1.selected_candidates[0].candidate_id == "cand-1"
    assert r1.selected_candidates[0].hook_score is None
    assert r1.selected_candidates[0].engagement_score == 80.0
    # Educational e1 should rank ahead of second storytelling s2 due to diversity tie-breaker
    ids = [c.candidate_id for c in r1.selected_candidates]
    assert ids.index("cand-4") < ids.index("cand-3")
    print("  [PASS] Missing optional scores, diversity tie-breaker, and determinism verified")


def run_all_tests():
    print("==================================================")
    print("STARTING CLIP SELECTION & RANKING TESTS (TASK 4.6)")
    print("==================================================")
    test_requested_counts_10_30_50_100_and_shortfall()
    test_eligibility_filtering_and_rejection_reasons()
    test_duplicate_and_overlap_filtering()
    test_missing_scores_diversity_and_determinism()
    print("==================================================")
    print("ALL 4 CLIP SELECTION TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_tests()
