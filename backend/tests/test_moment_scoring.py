import sys
from pathlib import Path

from pydantic import ValidationError

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.moment_detection import MomentCandidate, MomentCategory
from app.services.moment_scoring_service import (
    DeterministicMomentScorer,
    classify_candidate_category,
    score_candidate,
)


def _cand(text: str, start: float = 0.0, end: float = 20.0) -> MomentCandidate:
    return MomentCandidate(
        video_id="vid-score-test",
        start_time=start,
        end_time=end,
        duration=end - start,
        transcript_text=text,
    )


def test_engagement_signals_and_normalization():
    print("\n--- 1. Testing Engagement Signals & Normalization (0-100) ---")
    curiosity = score_candidate(
        _cand(
            "Did you know most people don't realize why this matters? "
            "Here's why the truth is shocking, and that's why it changed everything!"
        )
    )
    opinion = score_candidate(
        _cand(
            "Unpopular opinion: stop doing this immediately because it is completely wrong. "
            "However, most people disagree and that is the problem."
        )
    )
    neutral = score_candidate(
        _cand("Today we walked to the store and bought some groceries for dinner.")
    )

    assert 0.0 <= curiosity.engagement_score <= 100.0
    assert 0.0 <= opinion.engagement_score <= 100.0
    assert 0.0 <= neutral.engagement_score <= 100.0
    assert curiosity.engagement_score > neutral.engagement_score
    assert opinion.engagement_score > neutral.engagement_score
    print(
        f"  [PASS] Curiosity={curiosity.engagement_score}, Opinion={opinion.engagement_score}, "
        f"Neutral={neutral.engagement_score}"
    )


def test_category_classification_and_conflicts():
    print("\n--- 2. Testing Conservative Category Classification & Conflicts ---")
    story = score_candidate(
        _cand("Years ago, one day when I opened the door, it turned out to be an unforgettable story.")
    )
    edu = score_candidate(
        _cand("Let me explain step by step how to apply this principle for example in your code.")
    )
    emo = score_candidate(
        _cand("It was heartbreaking and terrifying, and I felt so grateful through the tears.")
    )
    weak = score_candidate(_cand("The weather looks fine today and tomorrow."))
    # Conflicting signals: 2 storytelling + 2 educational -> tie -> UNKNOWN
    conflicting = score_candidate(
        _cand("Years ago one day I wanted to explain step by step how this works.")
    )

    assert story.category == MomentCategory.STORYTELLING
    assert edu.category == MomentCategory.EDUCATIONAL
    assert emo.category == MomentCategory.EMOTIONAL
    assert weak.category == MomentCategory.UNKNOWN
    assert conflicting.category == MomentCategory.UNKNOWN
    print("  [PASS] Storytelling, educational, emotional, weak->unknown, and conflict->unknown verified")


def test_quality_confidence_metadata_and_missing_metadata():
    print("\n--- 3. Testing Quality Score, Confidence Metadata & Missing Metadata ---")
    text = (
        "Why do so many creators struggle with retention? Because they bury the lead, "
        "which means viewers leave before the payoff arrives."
    )
    cand = _cand(text, start=10.0, end=30.0)

    good_segments = [
        {
            "start_time": 10.0,
            "end_time": 30.0,
            "avg_log_probability": -0.12,
            "no_speech_probability": 0.02,
        }
    ]
    bad_segments = [
        {
            "start_time": 10.0,
            "end_time": 30.0,
            "avg_log_probability": -1.45,
            "no_speech_probability": 0.85,
        }
    ]

    scored_good = score_candidate(cand, transcript_segments=good_segments)
    scored_bad = score_candidate(cand, transcript_segments=bad_segments)
    scored_missing = score_candidate(cand, transcript_segments=None)

    assert 0.0 <= scored_good.quality_score <= 100.0
    assert 0.0 <= scored_bad.quality_score <= 100.0
    assert 0.0 <= scored_missing.quality_score <= 100.0
    assert scored_bad.quality_score < scored_good.quality_score
    # Confidence metadata must NOT alter engagement score
    assert scored_good.engagement_score == scored_bad.engagement_score == scored_missing.engagement_score
    assert scored_good.detection_metadata["scoring"]["confidence_metadata_used"] is True
    assert scored_missing.detection_metadata["scoring"]["confidence_metadata_used"] is False
    print("  [PASS] Unreliable metadata lowers quality without altering engagement")


def test_preservation_empty_text_and_batch_consistency():
    print("\n--- 4. Testing Timestamp/Text Preservation, Empty Text & Batch Consistency ---")
    # Blank text rejected by MomentCandidate contract
    try:
        _cand("   ")
        assert False, "Expected ValidationError for blank transcript_text"
    except ValidationError:
        pass

    c1 = _cand("Here's why this matters! Because it works.", start=5.25, end=22.75)
    c2 = _cand("Just a plain sentence about walking.", start=25.0, end=42.0)

    scorer = DeterministicMomentScorer()
    batch1 = scorer.score_candidates([c1, c2])
    batch2 = scorer.score_candidates([c1, c2])

    assert len(batch1) == 2
    assert batch1[0].start_time == 5.25 and batch1[0].end_time == 22.75
    assert batch1[0].transcript_text == c1.transcript_text
    assert batch1[0].hook_text is None
    assert batch1[0].engagement_score == batch2[0].engagement_score
    assert batch1[0].quality_score == batch2[0].quality_score
    print("  [PASS] Preservation, blank-text rejection, and deterministic batch scoring verified")


def run_all_tests():
    print("==================================================")
    print("STARTING MOMENT SCORING ENGINE TESTS (TASK 4.3)")
    print("==================================================")
    test_engagement_signals_and_normalization()
    test_category_classification_and_conflicts()
    test_quality_confidence_metadata_and_missing_metadata()
    test_preservation_empty_text_and_batch_consistency()
    print("==================================================")
    print("ALL 4 MOMENT SCORING TEST GROUPS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_all_tests()
