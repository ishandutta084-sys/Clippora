"""
Chunk Transcript Merging Service (Phase 8.2B).

Converts chunk-relative Faster-Whisper transcripts into one continuous,
chronological, global-timestamped TranscriptionResult while deduplicating
overlapping chunk boundary artifacts without removing legitimate repeated speech.
"""

from collections import Counter
from dataclasses import dataclass
import re
from typing import Dict, List, Optional, Sequence, Tuple

from app.services.transcription_service import (
    TranscriptMetadata,
    TranscriptSegment,
    TranscriptionResult,
)


@dataclass(frozen=True)
class ChunkTranscriptionOutput:
    """Result from transcribing a single audio chunk."""

    chunk_index: int
    chunk_start: float
    chunk_end: float
    result: TranscriptionResult


def _normalize_tokens(text: str) -> List[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def _is_boundary_duplicate(prev_text: str, curr_text: str) -> bool:
    """
    Detect whether two adjacent segments across a chunk overlap boundary
    represent the same spoken utterance duplicated by overlapping audio.
    """
    t1 = _normalize_tokens(prev_text)
    t2 = _normalize_tokens(curr_text)
    if not t1 or not t2:
        return False
    s1 = " ".join(t1)
    s2 = " ".join(t2)
    if s1 == s2 or s1 in s2 or s2 in s1:
        return True
    set1, set2 = set(t1), set(t2)
    overlap = len(set1 & set2)
    union = len(set1 | set2)
    if union == 0:
        return False
    return (overlap / union) >= 0.6


def _select_global_language(
    outputs: Sequence[ChunkTranscriptionOutput],
) -> Tuple[Optional[str], Optional[float]]:
    """Aggregate detected language and probability across speech-bearing chunks."""
    lang_weights: Counter[str] = Counter()
    lang_probs: Dict[str, List[float]] = {}

    for out in outputs:
        meta = out.result.metadata
        lang = meta.detected_language
        if not lang:
            continue
        weight = max(1, len(out.result.segments)) if out.result.has_speech else 0
        if weight == 0 and not any(o.result.has_speech for o in outputs):
            weight = 1
        if weight > 0:
            lang_weights[lang] += weight
            if meta.language_probability is not None:
                lang_probs.setdefault(lang, []).append(meta.language_probability)

    if not lang_weights:
        return None, None

    best_lang = lang_weights.most_common(1)[0][0]
    probs = lang_probs.get(best_lang, [])
    avg_prob = round(sum(probs) / len(probs), 4) if probs else None
    return best_lang, avg_prob


def merge_chunk_transcripts(
    chunk_outputs: Sequence[ChunkTranscriptionOutput],
    *,
    total_processing_duration: Optional[float] = None,
) -> TranscriptionResult:
    """
    Merge chunked TranscriptionResult objects into a single chronological
    TranscriptionResult with global video timestamps and deduplicated overlap boundaries.
    """
    if not chunk_outputs:
        return TranscriptionResult(
            metadata=TranscriptMetadata(
                detected_language=None,
                language_probability=None,
                audio_duration=0.0,
                processing_duration=round(total_processing_duration or 0.0, 4),
            ),
            segments=[],
            has_speech=False,
        )

    ordered = sorted(chunk_outputs, key=lambda c: c.chunk_index)
    merged_segments: List[TranscriptSegment] = []

    for idx, chunk in enumerate(ordered):
        prev_chunk = ordered[idx - 1] if idx > 0 else None
        next_chunk = ordered[idx + 1] if idx + 1 < len(ordered) else None

        # Midpoints of overlap zones with adjacent chunks
        left_boundary: Optional[float] = None
        if prev_chunk is not None and prev_chunk.chunk_end > chunk.chunk_start:
            left_boundary = (prev_chunk.chunk_end + chunk.chunk_start) / 2.0

        right_boundary: Optional[float] = None
        if next_chunk is not None and chunk.chunk_end > next_chunk.chunk_start:
            right_boundary = (chunk.chunk_end + next_chunk.chunk_start) / 2.0

        for seg in chunk.result.segments:
            g_start = round(chunk.chunk_start + seg.start, 4)
            g_end = round(min(chunk.chunk_end, chunk.chunk_start + seg.end), 4)
            if g_end < g_start:
                g_end = g_start

            seg_mid = (g_start + g_end) / 2.0

            if left_boundary is not None and seg_mid < left_boundary:
                continue
            if right_boundary is not None and seg_mid > right_boundary:
                continue

            # Guard against duplicate utterances straddling the overlap midpoint
            if merged_segments:
                prev_seg = merged_segments[-1]
                in_overlap_zone = (
                    prev_chunk is not None
                    and g_start <= prev_chunk.chunk_end + 0.5
                    and g_start >= prev_chunk.chunk_start - 0.5
                )
                if in_overlap_zone and prev_seg.end > g_start + 0.05:
                    if _is_boundary_duplicate(prev_seg.text, seg.text):
                        continue
                if g_start < prev_seg.end:
                    g_start = prev_seg.end
                    if g_end < g_start:
                        g_end = g_start

            merged_segments.append(
                TranscriptSegment(
                    start=g_start,
                    end=g_end,
                    text=seg.text,
                    avg_logprob=seg.avg_logprob,
                    no_speech_prob=seg.no_speech_prob,
                )
            )

    detected_lang, lang_prob = _select_global_language(ordered)
    audio_duration = round(max(c.chunk_end for c in ordered), 4)
    proc_dur = (
        round(total_processing_duration, 4)
        if total_processing_duration is not None
        else round(sum(c.result.metadata.processing_duration for c in ordered), 4)
    )
    has_speech = any(s.text.strip() for s in merged_segments)

    return TranscriptionResult(
        metadata=TranscriptMetadata(
            detected_language=detected_lang,
            language_probability=lang_prob,
            audio_duration=audio_duration,
            processing_duration=proc_dur,
        ),
        segments=merged_segments,
        has_speech=has_speech,
    )
