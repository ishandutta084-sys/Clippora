"""
Deterministic Interesting-Moment Scoring Engine (Phase 4, Task 4.3).

Evaluates extracted MomentCandidate windows using configurable Python heuristics
across linguistic engagement signals, content structure, and optional Faster-Whisper
confidence metadata. Scores are heuristic ranking signals normalized to 0-100.
"""

import re
from typing import Any, Dict, List, Optional, Sequence

from app.core.config import settings
from app.services.moment_detection.interfaces import CandidateScorer
from app.services.moment_detection.models import MomentCandidate, MomentCategory

_CURIOSITY_HOOK_PHRASES = (
    "here is why",
    "here's why",
    "the secret",
    "nobody talks about",
    "most people don't",
    "most people do not",
    "did you know",
    "what happened",
    "you won't believe",
    "the truth is",
    "biggest mistake",
    "why this matters",
    "listen closely",
    "watch what happens",
)

_OPINION_CONTRAST_PHRASES = (
    "actually",
    "however",
    "instead",
    "unpopular opinion",
    "the problem is",
    "stop doing",
    "i disagree",
    "on the other hand",
    "contrary to",
    "completely wrong",
    "myth",
    "overrated",
    "underrated",
    "but ",
)

_STORYTELLING_PHRASES = (
    "one day",
    "at first",
    "when i",
    "then we",
    "suddenly",
    "eventually",
    "turned out",
    "remember when",
    "years ago",
    "months ago",
    "the moment",
    "long story short",
)

_EMOTIONAL_SURPRISE_PHRASES = (
    "amazing",
    "shocking",
    "insane",
    "incredible",
    "heartbreaking",
    "terrifying",
    "unbelievable",
    "mind-blowing",
    "devastating",
    "hilarious",
    "crazy",
    "wow",
    "love it",
    "hate it",
)

_QUESTION_STARTERS = ("why ", "how ", "what if", "have you", "do you", "can you", "would you", "is it")

_PAYOFF_ENDING_PHRASES = (
    "that's why",
    "that is why",
    "in the end",
    "the takeaway",
    "lesson",
    "changed everything",
    "therefore",
    "which means",
    "ultimately",
    "finally",
)

_COHERENCE_CONNECTORS = (
    "because",
    "therefore",
    "so ",
    "which ",
    "when ",
    "if ",
    "although",
    "since ",
    "then ",
)

_CATEGORY_LEXICONS: Dict[MomentCategory, tuple[str, ...]] = {
    MomentCategory.STORYTELLING: (
        "one day",
        "when i",
        "at first",
        "suddenly",
        "eventually",
        "turned out",
        "years ago",
        "story",
        "happened to me",
    ),
    MomentCategory.EDUCATIONAL: (
        "how to",
        "step by step",
        "for example",
        "the reason",
        "works because",
        "definition",
        "explain",
        "principle",
        "tutorial",
        "learn",
    ),
    MomentCategory.FUNNY: (
        "hilarious",
        "joke",
        "laughing",
        "comedy",
        "ridiculous",
        "funny",
        "laughed",
        "absurd",
    ),
    MomentCategory.EMOTIONAL: (
        "heartbreaking",
        "grateful",
        "tears",
        "cried",
        "proud",
        "scared",
        "terrifying",
        "devastating",
        "felt so",
    ),
    MomentCategory.CONTROVERSIAL: (
        "unpopular opinion",
        "completely wrong",
        "disagree",
        "overrated",
        "myth",
        "stop doing",
        "lie",
        "broken",
    ),
    MomentCategory.SURPRISING: (
        "shocking",
        "unbelievable",
        "mind-blowing",
        "nobody talks about",
        "you won't believe",
        "plot twist",
        "unexpected",
        "surprising",
    ),
    MomentCategory.MOTIVATIONAL: (
        "never give up",
        "keep going",
        "discipline",
        "mindset",
        "consistency",
        "believe in",
        "you can do",
        "succeed",
        "push through",
    ),
    MomentCategory.OPINION: (
        "i think",
        "in my opinion",
        "i believe",
        "honestly",
        "personally",
        "my take",
        "the truth is",
    ),
}


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def _count_phrase_hits(text_lower: str, phrases: tuple[str, ...]) -> int:
    return sum(1 for phrase in phrases if phrase in text_lower)


def _compute_engagement_signals(text: str) -> Dict[str, float]:
    lower = text.lower()
    opening = lower[:140]
    ending = lower[-140:]

    curiosity = _clamp(_count_phrase_hits(lower, _CURIOSITY_HOOK_PHRASES) / 2.0)
    opinion = _clamp(_count_phrase_hits(lower, _OPINION_CONTRAST_PHRASES) / 2.0)
    story = _clamp(_count_phrase_hits(lower, _STORYTELLING_PHRASES) / 2.0)

    emo_hits = _count_phrase_hits(lower, _EMOTIONAL_SURPRISE_PHRASES) + (1 if "!" in text else 0)
    emotional = _clamp(emo_hits / 2.0)

    has_q_mark = "?" in opening
    has_q_start = any(opening.lstrip().startswith(q) for q in _QUESTION_STARTERS)
    question_open = 1.0 if (has_q_mark or has_q_start) else (0.5 if "?" in lower else 0.0)

    payoff_hits = _count_phrase_hits(ending, _PAYOFF_ENDING_PHRASES)
    ends_strong = 0.5 if text.strip().endswith(("!", ".")) else 0.0
    payoff = _clamp((payoff_hits * 0.5) + ends_strong)

    return {
        "curiosity_hook": round(curiosity, 4),
        "opinion_contrast": round(opinion, 4),
        "storytelling": round(story, 4),
        "emotional_surprise": round(emotional, 4),
        "question_opening": round(question_open, 4),
        "payoff_ending": round(payoff, 4),
    }


def _compute_reliability_signal(
    candidate: MomentCandidate,
    transcript_segments: Optional[Sequence[Dict[str, Any]]],
) -> tuple[float, bool]:
    if not transcript_segments:
        return 0.7, False

    overlapping = [
        seg
        for seg in transcript_segments
        if float(seg.get("end_time", 0.0)) > candidate.start_time
        and float(seg.get("start_time", 0.0)) < candidate.end_time
    ]
    if not overlapping:
        return 0.7, False

    logprobs = [
        float(s["avg_log_probability"])
        for s in overlapping
        if s.get("avg_log_probability") is not None
    ]
    no_speeches = [
        float(s["no_speech_probability"])
        for s in overlapping
        if s.get("no_speech_probability") is not None
    ]

    if not logprobs and not no_speeches:
        return 0.7, False

    prob_score = 0.7
    if logprobs:
        avg_lp = sum(logprobs) / len(logprobs)
        prob_score = _clamp(1.0 + (avg_lp / 1.5))

    speech_score = 0.7
    if no_speeches:
        avg_ns = sum(no_speeches) / len(no_speeches)
        speech_score = _clamp(1.0 - avg_ns)

    return round((0.6 * prob_score) + (0.4 * speech_score), 4), True


def _compute_quality_signals(
    candidate: MomentCandidate,
    transcript_segments: Optional[Sequence[Dict[str, Any]]],
) -> tuple[Dict[str, float], bool]:
    text = candidate.transcript_text.strip()
    words = re.findall(r"\b\w+\b", text)
    word_count = len(words)

    reliability, has_conf = _compute_reliability_signal(candidate, transcript_segments)

    # Coherence: adequate word count + logical connectors + lexical diversity
    lower = text.lower()
    connector_hits = _count_phrase_hits(lower, _COHERENCE_CONNECTORS)
    length_score = _clamp(word_count / 20.0)
    connector_score = _clamp(connector_hits / 2.0)
    coherence = round((0.65 * length_score) + (0.35 * connector_score), 4)

    # Sentence boundaries: clean start & complete ending punctuation
    starts_clean = 0.5 if (text and (text[0].isupper() or text[0].isdigit())) else 0.25
    ends_clean = 0.5 if text.endswith((".", "!", "?")) else 0.1
    boundaries = round(starts_clean + ends_clean, 4)

    # Speech density (words per second)
    wps = word_count / max(candidate.duration, 0.1)
    if 1.5 <= wps <= 3.8:
        density = 1.0
    elif wps < 1.5:
        density = _clamp(wps / 1.5)
    else:
        density = _clamp(1.0 - ((wps - 3.8) / 3.0))

    return (
        {
            "transcript_reliability": reliability,
            "coherence": coherence,
            "sentence_boundaries": boundaries,
            "speech_density": round(density, 4),
        },
        has_conf,
    )


def classify_candidate_category(text: str) -> tuple[MomentCategory, Dict[str, int]]:
    """
    Conservatively classify candidate text into a MomentCategory.
    Returns MomentCategory.UNKNOWN if evidence is weak or conflicting.
    """
    lower = text.lower()
    scores: Dict[str, int] = {}
    for category, lexicon in _CATEGORY_LEXICONS.items():
        hits = _count_phrase_hits(lower, lexicon)
        if hits > 0:
            scores[category.value] = hits

    if not scores:
        return MomentCategory.UNKNOWN, scores

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    top_cat, top_hits = ranked[0]
    second_hits = ranked[1][1] if len(ranked) > 1 else 0

    if top_hits < settings.moment_category_min_confidence or top_hits == second_hits:
        return MomentCategory.UNKNOWN, scores

    return MomentCategory(top_cat), scores


def _weighted_normalize_100(signals: Dict[str, float], weights: Dict[str, float]) -> float:
    total_weight = sum(weights.values())
    if total_weight <= 0.0:
        return 0.0
    weighted_sum = sum(signals[k] * weights[k] for k in signals)
    return round(_clamp((weighted_sum / total_weight) * 100.0, 0.0, 100.0), 2)


def score_candidate(
    candidate: MomentCandidate,
    transcript_segments: Optional[Sequence[Dict[str, Any]]] = None,
) -> MomentCandidate:
    """
    Score a single MomentCandidate for engagement (0-100), quality (0-100),
    and preliminary category without mutating timestamps or transcript text.
    """
    eng_signals = _compute_engagement_signals(candidate.transcript_text)
    eng_weights = {
        "curiosity_hook": settings.moment_weight_curiosity_hook,
        "opinion_contrast": settings.moment_weight_opinion_contrast,
        "storytelling": settings.moment_weight_storytelling,
        "emotional_surprise": settings.moment_weight_emotional_surprise,
        "question_opening": settings.moment_weight_question_opening,
        "payoff_ending": settings.moment_weight_payoff_ending,
    }
    engagement_score = _weighted_normalize_100(eng_signals, eng_weights)

    qual_signals, has_conf = _compute_quality_signals(candidate, transcript_segments)
    qual_weights = {
        "transcript_reliability": settings.moment_weight_transcript_reliability,
        "coherence": settings.moment_weight_coherence,
        "sentence_boundaries": settings.moment_weight_sentence_boundaries,
        "speech_density": settings.moment_weight_speech_density,
    }
    quality_score = _weighted_normalize_100(qual_signals, qual_weights)

    category, category_hits = classify_candidate_category(candidate.transcript_text)

    updated_meta = dict(candidate.detection_metadata)
    updated_meta["scoring"] = {
        "engagement_signals": eng_signals,
        "quality_signals": qual_signals,
        "category_hits": category_hits,
        "confidence_metadata_used": has_conf,
    }

    return candidate.model_copy(
        update={
            "engagement_score": engagement_score,
            "quality_score": quality_score,
            "category": category,
            "detection_metadata": updated_meta,
        }
    )


class DeterministicMomentScorer(CandidateScorer):
    """Concrete CandidateScorer implementation using deterministic Python heuristics."""

    def __init__(
        self,
        transcript_segments: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> None:
        self.transcript_segments = transcript_segments

    def score_candidates(
        self,
        candidates: Sequence[MomentCandidate],
    ) -> List[MomentCandidate]:
        return [
            score_candidate(cand, transcript_segments=self.transcript_segments)
            for cand in candidates
        ]


def score_candidates(
    candidates: Sequence[MomentCandidate],
    transcript_segments: Optional[Sequence[Dict[str, Any]]] = None,
) -> List[MomentCandidate]:
    """Score a sequence of MomentCandidate objects deterministically."""
    return DeterministicMomentScorer(transcript_segments=transcript_segments).score_candidates(
        candidates
    )
