import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.context_hook_service import (
    DeterministicHookAnalyzer,
    analyze_candidate_context_and_hook,
)
from app.services.moment_detection import HookType, MomentCandidate


def _cand(
    text: str,
    start: float = 10.0,
    end: float = 28.0,
    eng: float | None = 72.5,
    qual: float | None = 81.0,
) -> MomentCandidate:
    return MomentCandidate(
        video_id="vid-hook-test",
        start_time=start,
        end_time=end,
        duration=end - start,
        transcript_text=text,
        engagement_score=eng,
        quality_score=qual,
    )


def test_hook_types_and_verbatim_preservation():
    print("\n--- 1. Testing Hook Types & Verbatim Transcript Wording ---")
    cases = [
        (
            "Here's why most people don't realize the secret behind fast builds. Let me show you the full process.",
            HookType.CURIOSITY,
            "Here's why most people don't realize the secret behind fast builds.",
        ),
        (
            "Why do developers keep repeating this mistake? Here is the simple fix for your workflow.",
            HookType.QUESTION,
            "Why do developers keep repeating this mistake?",
        ),
        (
            "Unpopular opinion: stop doing manual builds every morning. Automation saves hours every week.",
            HookType.OPINION,
            "Unpopular opinion: stop doing manual builds every morning.",
        ),
        (
            "However, everyone thinks more meetings solve alignment. Real clarity comes from written specs.",
            HookType.CONTRAST,
            "However, everyone thinks more meetings solve alignment.",
        ),
        (
            "Years ago, when I shipped my first backend service, it crashed in five minutes. That taught me everything.",
            HookType.STORYTELLING,
            "Years ago, when I shipped my first backend service, it crashed in five minutes.",
        ),
    ]

    for text, expected_type, expected_hook in cases:
        res = analyze_candidate_context_and_hook(_cand(text))
        assert res.hook_type == expected_type, f"Expected {expected_type}, got {res.hook_type}"
        assert res.hook_text == expected_hook
        assert res.hook_text in res.transcript_text, "Hook must be verbatim substring of transcript"
        assert 0.0 <= res.hook_score <= 100.0
        assert 0.0 <= res.context_score <= 100.0
        # Existing scores and timestamps preserved
        assert res.engagement_score == 72.5
        assert res.quality_score == 81.0
        assert res.start_time == 10.0 and res.end_time == 28.0
    print("  [PASS] Curiosity, question, opinion, contrast, storytelling, and verbatim hooks verified")


def test_no_hook_and_ambiguous_signals():
    print("\n--- 2. Testing Weak/No Hook & Ambiguous Signals ---")
    neutral = analyze_candidate_context_and_hook(
        _cand("We walked down the street and checked the schedule for tomorrow afternoon.")
    )
    assert neutral.hook_text is None
    assert neutral.hook_type == HookType.UNKNOWN
    assert neutral.hook_score == 0.0

    # Ambiguous: 1 hit for question + 1 hit for contrast in same sentence -> UNKNOWN type
    ambiguous = analyze_candidate_context_and_hook(
        _cand("However, is this really the best approach for small teams?")
    )
    assert ambiguous.hook_type == HookType.UNKNOWN
    assert ambiguous.detection_metadata["hook_metadata"]["ambiguous"] is True
    print("  [PASS] No-hook and ambiguous-signal handling verified")


def test_context_analysis_mid_sentence_missing_context_and_neighbors():
    print("\n--- 3. Testing Mid-Sentence Starts, Missing Context & Neighboring Segments ---")
    # Starts mid-sentence with lowercase/conjunction and lacks clear ending
    mid = analyze_candidate_context_and_hook(
        _cand("and that is why it failed without warning")
    )
    ctx_mid = mid.detection_metadata["context_analysis"]
    assert ctx_mid["starts_mid_sentence"] is True
    assert ctx_mid["has_clear_ending"] is False
    assert ctx_mid["has_complete_thought"] is False
    assert "starts_mid_sentence" in ctx_mid["missing_context_indicators"]
    assert mid.context_score < 40.0

    # Neighboring segment ends without punctuation -> flags mid-sentence without expanding timestamps
    neighbors = [
        {"start_time": 0.0, "end_time": 10.0, "text": "When we looked at the logs we saw"},
    ]
    with_neighbor = analyze_candidate_context_and_hook(
        _cand("It crashed immediately after startup. Then we fixed the bug.", start=10.0, end=28.0),
        neighboring_segments=neighbors,
    )
    assert with_neighbor.start_time == 10.0 and with_neighbor.end_time == 28.0
    assert with_neighbor.detection_metadata["context_analysis"]["starts_mid_sentence"] is True
    assert "unresolved_opening_pronoun" in with_neighbor.detection_metadata["context_analysis"]["missing_context_indicators"]

    # Complete, self-contained thought
    complete = analyze_candidate_context_and_hook(
        _cand("Engineers often overlook simple caching because premature optimization feels risky, so benchmarks matter.")
    )
    assert complete.detection_metadata["context_analysis"]["has_complete_thought"] is True
    assert complete.detection_metadata["context_analysis"]["has_clear_ending"] is True
    assert complete.context_score == 100.0
    print("  [PASS] Mid-sentence, missing context, neighbor checks, and complete thoughts verified")


def test_batch_analyzer_and_error_resilience():
    print("\n--- 4. Testing Batch DeterministicHookAnalyzer & Error Resilience ---")
    c1 = _cand("Why does local AI matter? Because privacy and zero API cost win.", eng=None, qual=None)
    c2 = _cand("Short.", start=30.0, end=45.0)
    analyzer = DeterministicHookAnalyzer()
    results = analyzer.analyze_hooks([c1, c2])
    assert len(results) == 2
    assert results[0].hook_type == HookType.QUESTION
    assert results[1].context_score < results[0].context_score
    print("  [PASS] Batch analyzer and missing-scoring-metadata resilience verified")


def run_all_tests():
    print("==================================================")
    print("STARTING CONTEXT & HOOK DETECTION TESTS (TASK 4.4)")
    print("==================================================")
    test_hook_types_and_verbatim_preservation()
    test_no_hook_and_ambiguous_signals()
    test_context_analysis_mid_sentence_missing_context_and_neighbors()
    test_batch_analyzer_and_error_resilience()
    print("==================================================")
    print("ALL 4 CONTEXT & HOOK TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_tests()
