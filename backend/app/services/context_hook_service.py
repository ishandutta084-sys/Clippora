"""
Deterministic Context Analysis & Hook Detection Service (Phase 4, Task 4.4).

Evaluates whether an extracted MomentCandidate makes sense independently,
checks for mid-sentence starts or unresolved references, and selects the
strongest verbatim opening hook sentence from the actual transcript text.
"""

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.core.config import settings
from app.services.moment_detection.interfaces import HookAnalyzer
from app.services.moment_detection.models import HookType, MomentCandidate

_CONTINUATION_STARTERS = (
    "and ",
    "but ",
    "so ",
    "because ",
    "or ",
    "then ",
    "which ",
    "that ",
)

_UNRESOLVED_PRONOUN_STARTERS = (
    "it ",
    "it's ",
    "this ",
    "that ",
    "they ",
    "them ",
    "he ",
    "she ",
    "those ",
    "these ",
)

_HOOK_PATTERNS: Dict[HookType, Tuple[str, ...]] = {
    HookType.QUESTION: (
        "?",
        "why ",
        "how ",
        "what if",
        "have you",
        "do you",
        "can you",
        "would you",
    ),
    HookType.CURIOSITY: (
        "here's why",
        "here is why",
        "the secret",
        "nobody talks about",
        "most people don't",
        "most people do not",
        "did you know",
        "you won't believe",
        "the truth is",
        "biggest mistake",
        "watch what happens",
    ),
    HookType.SURPRISE: (
        "shocking",
        "unbelievable",
        "mind-blowing",
        "plot twist",
        "unexpected",
        "insane",
        "crazy",
        "surprising",
    ),
    HookType.OPINION: (
        "unpopular opinion",
        "the problem is",
        "stop doing",
        "completely wrong",
        "i disagree",
        "overrated",
        "underrated",
        "myth",
        "i believe",
    ),
    HookType.CONTRAST: (
        "however",
        "instead",
        "on the other hand",
        "contrary to",
        "actually,",
        "unlike ",
        "everyone thinks",
    ),
    HookType.STORYTELLING: (
        "one day",
        "years ago",
        "when i",
        "at first",
        "remember when",
        "the moment",
        "long story short",
    ),
}

_SENTENCE_ENDINGS = (".", "!", "?")


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def _split_verbatim_sentences(text: str) -> List[str]:
    """Split text into trimmed verbatim sentences without altering words or punctuation."""
    matches = [m.group(0).strip() for m in re.finditer(r"[^.!?]+[.!?]?", text)]
    return [m for m in matches if m]


def analyze_context(
    candidate: MomentCandidate,
    neighboring_segments: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Analyze candidate context completeness without altering candidate timestamps or text.
    """
    text = candidate.transcript_text.strip()
    words = re.findall(r"\b\w+\b", text)
    word_count = len(words)
    lower = text.lower()

    indicators: List[str] = []
    notes: List[str] = []

    # 1. Mid-sentence opening check (own text + optional preceding neighbor)
    starts_lower = bool(text) and text[0].islower()
    starts_punct = bool(text) and text[0] in (",", ";", ":")
    starts_conj = any(lower.startswith(prefix) for prefix in _CONTINUATION_STARTERS)

    neighbor_incomplete = False
    if neighboring_segments:
        preceding = [
            seg
            for seg in neighboring_segments
            if float(seg.get("end_time", 0.0)) <= candidate.start_time + 1e-3
        ]
        if preceding:
            preceding.sort(key=lambda s: float(s.get("end_time", 0.0)))
            prev_text = str(preceding[-1].get("text", "")).strip()
            if prev_text and not prev_text.endswith(_SENTENCE_ENDINGS):
                neighbor_incomplete = True

    starts_mid_sentence = starts_lower or starts_punct or starts_conj or neighbor_incomplete
    if starts_mid_sentence:
        indicators.append("starts_mid_sentence")
        notes.append("Opening appears to continue mid-sentence.")

    # 2. Unresolved opening pronoun/reference check
    has_unresolved_pronoun = any(lower.startswith(p) for p in _UNRESOLVED_PRONOUN_STARTERS)
    if has_unresolved_pronoun:
        indicators.append("unresolved_opening_pronoun")
        notes.append("Opening starts with a pronoun that may require prior context.")

    # 3. Clear ending check
    has_clear_ending = bool(text) and text.endswith(_SENTENCE_ENDINGS)
    if not has_clear_ending:
        indicators.append("lacks_clear_ending")
        notes.append("Candidate does not end with terminal punctuation.")

    # 4. Complete thought check
    has_complete_thought = (
        word_count >= 8
        and not starts_mid_sentence
        and (has_clear_ending or word_count >= 14)
    )
    if not has_complete_thought:
        indicators.append("incomplete_thought")
        notes.append("Candidate may lack a self-contained complete thought.")

    score = 100.0
    if starts_mid_sentence:
        score -= 30.0
    if has_unresolved_pronoun:
        score -= 20.0
    if not has_complete_thought:
        score -= 25.0
    if not has_clear_ending:
        score -= 20.0
    if word_count < 8:
        score -= 25.0

    context_score = round(_clamp(score), 2)

    return {
        "context_score": context_score,
        "starts_mid_sentence": starts_mid_sentence,
        "has_complete_thought": has_complete_thought,
        "has_clear_ending": has_clear_ending,
        "missing_context_indicators": indicators,
        "context_notes": notes,
    }


def detect_hook(
    candidate: MomentCandidate,
    context_info: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Identify the strongest verbatim opening hook sentence in the candidate.
    Returns None for hook_text if no strong hook meets the conservative threshold.
    """
    sentences = _split_verbatim_sentences(candidate.transcript_text)
    if not sentences:
        return {
            "hook_text": None,
            "hook_type": HookType.UNKNOWN,
            "hook_score": 0.0,
            "hook_metadata": {"reason": "no_sentences_found", "signals": {}},
        }

    # Evaluate up to the first 2 sentences for an opening hook
    opening_candidates = sentences[:2]
    best_sentence: Optional[str] = None
    best_type = HookType.UNKNOWN
    best_score = 0.0
    best_signals: Dict[str, int] = {}
    is_ambiguous = False

    for idx, sent in enumerate(opening_candidates):
        sent_lower = sent.lower()
        type_hits: Dict[HookType, int] = {}

        for htype, patterns in _HOOK_PATTERNS.items():
            hits = sum(1 for p in patterns if p in sent_lower)
            if hits > 0:
                type_hits[htype] = hits

        if not type_hits:
            continue

        ranked = sorted(type_hits.items(), key=lambda item: item[1], reverse=True)
        top_type, top_hits = ranked[0]
        second_hits = ranked[1][1] if len(ranked) > 1 else 0

        # Base score from signal strength + opening position bonus
        raw_score = (top_hits * 35.0) + (20.0 if idx == 0 else 5.0)
        if idx == 0 and context_info.get("starts_mid_sentence"):
            raw_score -= 20.0
        if idx == 0 and "unresolved_opening_pronoun" in context_info.get("missing_context_indicators", []):
            raw_score -= 10.0

        candidate_score = round(_clamp(raw_score), 2)

        if candidate_score > best_score:
            best_score = candidate_score
            best_sentence = sent
            is_ambiguous = top_hits == second_hits and top_hits == 1
            best_type = HookType.UNKNOWN if is_ambiguous else top_type
            best_signals = {k.value: v for k, v in type_hits.items()}

    if best_sentence is None or best_score < settings.moment_hook_min_score:
        return {
            "hook_text": None,
            "hook_type": HookType.UNKNOWN,
            "hook_score": best_score,
            "hook_metadata": {
                "threshold": settings.moment_hook_min_score,
                "reason": "below_threshold",
                "signals": best_signals,
                "ambiguous": is_ambiguous,
            },
        }

    return {
        "hook_text": best_sentence,
        "hook_type": best_type,
        "hook_score": best_score,
        "hook_metadata": {
            "threshold": settings.moment_hook_min_score,
            "reason": "hook_detected",
            "signals": best_signals,
            "ambiguous": is_ambiguous,
        },
    }


def analyze_candidate_context_and_hook(
    candidate: MomentCandidate,
    neighboring_segments: Optional[Sequence[Dict[str, Any]]] = None,
) -> MomentCandidate:
    """
    Run deterministic context analysis and hook detection on a MomentCandidate,
    preserving candidate_id, video_id, timestamps, transcript_text, and existing scores.
    """
    try:
        context_info = analyze_context(candidate, neighboring_segments=neighboring_segments)
        hook_info = detect_hook(candidate, context_info=context_info)

        updated_meta = dict(candidate.detection_metadata)
        updated_meta["context_analysis"] = context_info
        updated_meta["hook_metadata"] = hook_info["hook_metadata"]

        return candidate.model_copy(
            update={
                "context_score": context_info["context_score"],
                "hook_text": hook_info["hook_text"],
                "hook_type": hook_info["hook_type"],
                "hook_score": hook_info["hook_score"],
                "detection_metadata": updated_meta,
            }
        )
    except Exception:
        # Never corrupt candidate or existing scores on unexpected analysis failure
        return candidate


class DeterministicHookAnalyzer(HookAnalyzer):
    """Concrete HookAnalyzer implementation for context & hook analysis."""

    def __init__(
        self,
        neighboring_segments: Optional[Sequence[Dict[str, Any]]] = None,
    ) -> None:
        self.neighboring_segments = neighboring_segments

    def analyze_hooks(
        self,
        candidates: Sequence[MomentCandidate],
    ) -> List[MomentCandidate]:
        return [
            analyze_candidate_context_and_hook(
                cand,
                neighboring_segments=self.neighboring_segments,
            )
            for cand in candidates
        ]
