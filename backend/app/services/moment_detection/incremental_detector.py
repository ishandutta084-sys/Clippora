"""
Incremental AI Moment Detection & Global Ranking Coordinator (Phase 8.2D).

Processes each Faster-Whisper transcript chunk as soon as it completes (in any order),
preserves global video timestamps, maintains neighboring context across chunk boundaries,
deduplicates overlapping candidates across chunks, separates provisional vs. finalized
candidates, publishes finalized top candidates early for rendering, and guarantees a
consistent global ranking on completion.
"""

from collections import Counter
from dataclasses import asdict, dataclass, field
import logging
import threading
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from app.core.config import settings
from app.services.boundary_optimization_service import optimize_candidates_boundaries
from app.services.clip_selection_service import (
    ClipSelectionResult,
    _check_eligibility,
    _compute_ranking_score,
    _overlap_ratio,
    select_final_clips,
)
from app.services.context_hook_service import analyze_candidate_context_and_hook
from app.services.moment_detection.candidate_extractor import extract_candidates_from_segments
from app.services.moment_detection.models import MomentCandidate
from app.services.moment_scoring_service import score_candidates
from app.services.transcription.transcript_merger import (
    ChunkTranscriptionOutput,
    _is_boundary_duplicate,
    merge_chunk_transcripts,
)
from app.services.transcription_service import TranscriptSegment

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IncrementalProgressSnapshot:
    """Truthful real-time counters for incremental transcription + moment detection."""

    transcript_chunks_completed: int
    transcript_chunks_remaining: int
    candidates_detected: int
    candidates_accepted: int
    candidates_rejected: int
    candidates_awaiting_context: int
    candidates_ready_for_rendering: int
    candidates_rendered: int
    duplicates_removed: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class _PoolEntry:
    candidate: MomentCandidate
    ranking_score: float
    source_chunks: Set[int] = field(default_factory=set)
    is_finalized: bool = False
    is_published_for_render: bool = False
    is_rendered: bool = False


class IncrementalMomentCoordinator:
    """
    Stateful, thread-safe coordinator for incremental moment detection,
    cross-chunk deduplication, global ranking, and early render publishing.
    """

    def __init__(
        self,
        video_id: str,
        total_chunks: int,
        *,
        requested_count: int = 10,
        video_duration: Optional[float] = None,
        min_duration: Optional[float] = None,
        max_duration: Optional[float] = None,
        min_quality_score: Optional[float] = None,
        max_overlap_ratio: Optional[float] = None,
        context_margin_seconds: float = 5.0,
    ) -> None:
        if requested_count not in settings.moment_allowed_clip_counts:
            raise ValueError(
                f"Unsupported requested_count={requested_count}. "
                f"Allowed values: {settings.moment_allowed_clip_counts}."
            )

        self.video_id = video_id
        self.total_chunks = max(1, int(total_chunks))
        self.requested_count = int(requested_count)
        self.video_duration = video_duration
        self.min_duration = (
            min_duration if min_duration is not None else settings.moment_min_duration_seconds
        )
        self.max_duration = (
            max_duration if max_duration is not None else settings.moment_max_duration_seconds
        )
        self.min_quality_score = (
            min_quality_score
            if min_quality_score is not None
            else settings.moment_selection_min_quality_score
        )
        self.min_context_score = settings.moment_context_min_score
        self.max_overlap_ratio = (
            max_overlap_ratio
            if max_overlap_ratio is not None
            else settings.moment_max_overlap_ratio
        )
        self.context_margin_seconds = max(0.0, float(context_margin_seconds))

        self._lock = threading.RLock()
        self._chunks: Dict[int, ChunkTranscriptionOutput] = {}
        self._chunk_bounds: Dict[int, Tuple[float, float]] = {}
        self._global_segments_by_chunk: Dict[int, List[Dict[str, Any]]] = {}
        self._processed_signatures: Dict[int, int] = {}

        self._pool: List[_PoolEntry] = []
        self._rejected_counts: Counter[str] = Counter()
        self._total_detected_raw = 0
        self._duplicates_removed = 0
        self._finalized = False
        self._total_detection_time = 0.0

    def _chunk_to_global_segment_dicts(
        self, chunk: ChunkTranscriptionOutput
    ) -> List[Dict[str, Any]]:
        """Convert chunk-relative TranscriptSegments to global dict format expected by Phase 4."""
        prev_chunk = self._chunks.get(chunk.chunk_index - 1)
        next_chunk = self._chunks.get(chunk.chunk_index + 1)

        left_boundary: Optional[float] = None
        if prev_chunk is not None and prev_chunk.chunk_end > chunk.chunk_start:
            left_boundary = (prev_chunk.chunk_end + chunk.chunk_start) / 2.0

        right_boundary: Optional[float] = None
        if next_chunk is not None and chunk.chunk_end > next_chunk.chunk_start:
            right_boundary = (chunk.chunk_end + next_chunk.chunk_start) / 2.0

        out: List[Dict[str, Any]] = []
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

            if out:
                prev_d = out[-1]
                if g_start < prev_d["end_time"]:
                    g_start = prev_d["end_time"]
                    if g_end < g_start:
                        g_end = g_start
            if g_end <= g_start or not seg.text.strip():
                continue

            out.append(
                {
                    "segment_index": 0,
                    "start_time": g_start,
                    "end_time": g_end,
                    "text": seg.text,
                }
            )
        return out

    def _assemble_context_segments(self, center_indices: Sequence[int]) -> List[Dict[str, Any]]:
        """
        Assemble chronological global segments covering `center_indices` plus any
        completed immediate neighbors (`idx - 1`, `idx + 1`) for cross-boundary context.
        """
        needed_indices: Set[int] = set()
        for idx in center_indices:
            for n in (idx - 1, idx, idx + 1):
                if n in self._chunks:
                    needed_indices.add(n)

        ordered_indices = sorted(needed_indices)
        # Re-normalize adjacent chunks in this slice using midpoint deduplication
        sub_chunks = [self._chunks[i] for i in ordered_indices]
        merged_res = merge_chunk_transcripts(sub_chunks)
        result: List[Dict[str, Any]] = []
        for idx, seg in enumerate(merged_res.segments):
            if seg.end <= seg.start or not seg.text.strip():
                continue
            result.append(
                {
                    "segment_index": idx,
                    "start_time": seg.start,
                    "end_time": seg.end,
                    "text": seg.text,
                }
            )
        return result

    def _is_interval_contextualized(self, start_time: float, end_time: float) -> bool:
        """
        Return True if all chunks overlapping `[start_time - margin, end_time + margin]`
        have completed (or the interval sits at a known chunk interior away from missing neighbors).
        """
        if len(self._chunks) >= self.total_chunks:
            return True

        # Check all completed chunks covering this interval
        covering = [
            idx
            for idx, (cs, ce) in self._chunk_bounds.items()
            if ce > start_time - self.context_margin_seconds
            and cs < end_time + self.context_margin_seconds
        ]
        if not covering:
            return False

        min_idx = min(covering)
        max_idx = max(covering)
        cs_min, _ = self._chunk_bounds[min_idx]
        _, ce_max = self._chunk_bounds[max_idx]

        # Needs left neighbor if interval is within context_margin of chunk start and chunk > 0
        if min_idx > 0 and (start_time - cs_min) < self.context_margin_seconds:
            if (min_idx - 1) not in self._chunks:
                return False

        # Needs right neighbor if interval is within context_margin of chunk end and chunk < total-1
        if max_idx < (self.total_chunks - 1) and (ce_max - end_time) < self.context_margin_seconds:
            if (max_idx + 1) not in self._chunks:
                return False

        return True

    def _run_detection_on_slice(
        self,
        segments: Sequence[Dict[str, Any]],
        source_chunks: Set[int],
    ) -> None:
        """Run Phase 4 extraction, scoring, hook analysis, boundary optimization, and pool merge."""
        if not segments:
            return

        t0 = time.perf_counter()
        raw_cands = extract_candidates_from_segments(
            video_id=self.video_id,
            segments=segments,
            min_duration=self.min_duration,
            max_duration=self.max_duration,
        )
        if not raw_cands:
            self._total_detection_time += time.perf_counter() - t0
            return

        scored = score_candidates(raw_cands, transcript_segments=segments)
        hooked = [
            analyze_candidate_context_and_hook(c, neighboring_segments=segments)
            for c in scored
        ]
        optimized = optimize_candidates_boundaries(
            hooked,
            transcript_segments=segments,
            video_duration=self.video_duration,
            min_duration=self.min_duration,
            max_duration=self.max_duration,
        )

        for cand in optimized:
            self._total_detected_raw += 1
            reason = _check_eligibility(
                cand,
                min_dur=self.min_duration,
                max_dur=self.max_duration,
                min_quality=self.min_quality_score,
                min_context=self.min_context_score,
            )
            if reason is not None:
                self._rejected_counts[reason] += 1
                continue

            rank_score, rank_meta = _compute_ranking_score(cand)
            cand.detection_metadata["ranking"] = rank_meta
            is_fin = self._is_interval_contextualized(cand.start_time, cand.end_time)
            self._merge_into_pool(
                _PoolEntry(
                    candidate=cand,
                    ranking_score=rank_score,
                    source_chunks=set(source_chunks),
                    is_finalized=is_fin,
                )
            )

        self._total_detection_time += time.perf_counter() - t0

    def _merge_into_pool(self, incoming: _PoolEntry) -> None:
        """
        Insert or refine a candidate in the global pool, deduplicating overlapping
        candidates across chunks while never overwriting already-rendered clips.
        """
        overlapping_indices: List[int] = []
        for idx, existing in enumerate(self._pool):
            ratio = _overlap_ratio(incoming.candidate, existing.candidate)
            same_exact = (
                abs(incoming.candidate.start_time - existing.candidate.start_time) < 0.5
                and abs(incoming.candidate.end_time - existing.candidate.end_time) < 0.5
            )
            if same_exact or ratio >= self.max_overlap_ratio:
                overlapping_indices.append(idx)

        if not overlapping_indices:
            self._pool.append(incoming)
            return

        # If any overlapping entry is already published/rendered, never render a duplicate
        for idx in overlapping_indices:
            existing = self._pool[idx]
            if existing.is_published_for_render or existing.is_rendered:
                self._duplicates_removed += 1
                existing.source_chunks.update(incoming.source_chunks)
                if not existing.is_finalized and incoming.is_finalized:
                    existing.is_finalized = True
                return

        # Among unrendered overlapping entries, keep the single strongest candidate
        best_existing_idx = max(
            overlapping_indices, key=lambda i: self._pool[i].ranking_score
        )
        best_existing = self._pool[best_existing_idx]

        # Replace if incoming is strictly stronger, or equal score with finalized status
        incoming_wins = (
            incoming.ranking_score > best_existing.ranking_score
            or (
                incoming.ranking_score == best_existing.ranking_score
                and incoming.is_finalized
                and not best_existing.is_finalized
            )
        )

        self._duplicates_removed += len(overlapping_indices)
        if incoming_wins:
            merged_chunks = set(incoming.source_chunks)
            for idx in overlapping_indices:
                merged_chunks.update(self._pool[idx].source_chunks)
            incoming.source_chunks = merged_chunks
            for idx in sorted(overlapping_indices, reverse=True):
                self._pool.pop(idx)
            self._pool.append(incoming)
        else:
            for idx in overlapping_indices:
                if idx != best_existing_idx:
                    best_existing.source_chunks.update(self._pool[idx].source_chunks)
            for idx in sorted(overlapping_indices, reverse=True):
                if idx != best_existing_idx:
                    self._pool.pop(idx)

    def _refresh_finalization_flags(self) -> None:
        """Re-evaluate provisional -> finalized status as new neighboring chunks arrive."""
        for entry in self._pool:
            if not entry.is_finalized:
                if self._is_interval_contextualized(
                    entry.candidate.start_time, entry.candidate.end_time
                ):
                    entry.is_finalized = True

    def process_chunk(self, chunk: ChunkTranscriptionOutput) -> IncrementalProgressSnapshot:
        """
        Process a newly completed (or retried) transcript chunk incrementally.
        Safe to call from worker threads in arbitrary chunk completion order.
        """
        with self._lock:
            sig = hash(
                tuple((s.start, s.end, s.text) for s in chunk.result.segments)
            )
            already_same = self._processed_signatures.get(chunk.chunk_index) == sig
            if already_same and chunk.chunk_index in self._chunks:
                return self.get_progress_snapshot()

            # If retried with different segments, drop unrendered provisional entries from this chunk only
            if chunk.chunk_index in self._chunks and not already_same:
                self._pool = [
                    e
                    for e in self._pool
                    if (
                        e.is_published_for_render
                        or e.is_rendered
                        or chunk.chunk_index not in e.source_chunks
                    )
                ]

            self._chunks[chunk.chunk_index] = chunk
            self._chunk_bounds[chunk.chunk_index] = (chunk.chunk_start, chunk.chunk_end)
            self._processed_signatures[chunk.chunk_index] = sig

            # Assemble slice with any already-completed neighbors for boundary context
            context_indices = [chunk.chunk_index]
            segments = self._assemble_context_segments(context_indices)
            covered_chunks = {
                i
                for i in (chunk.chunk_index - 1, chunk.chunk_index, chunk.chunk_index + 1)
                if i in self._chunks
            }
            self._run_detection_on_slice(segments, covered_chunks)
            self._refresh_finalization_flags()
            return self.get_progress_snapshot()

    def get_ranked_pool(self, *, finalized_only: bool = False) -> List[MomentCandidate]:
        """Return globally ranked candidates (highest ranking_score first)."""
        with self._lock:
            entries = [
                e for e in self._pool if (not finalized_only or e.is_finalized)
            ]
            entries.sort(key=lambda e: (-e.ranking_score, e.candidate.start_time))
            return [e.candidate for e in entries]

    def pop_ready_candidates_for_render(
        self, max_new: Optional[int] = None
    ) -> List[MomentCandidate]:
        """
        Return finalized, eligible candidates in global rank order that have not yet
        been published to rendering, respecting `requested_count`.
        """
        with self._lock:
            already_published = sum(1 for e in self._pool if e.is_published_for_render)
            remaining_slots = max(0, self.requested_count - already_published)
            if remaining_slots == 0:
                return []

            limit = remaining_slots if max_new is None else min(remaining_slots, max_new)
            ready = [
                e
                for e in self._pool
                if e.is_finalized and not e.is_published_for_render
            ]
            ready.sort(key=lambda e: (-e.ranking_score, e.candidate.start_time))
            chosen = ready[:limit]
            for entry in chosen:
                entry.is_published_for_render = True
            return [e.candidate for e in chosen]

    def mark_candidate_rendered(self, candidate_id: str) -> None:
        """Mark a published candidate as rendered so it is tracked truthfully."""
        with self._lock:
            for entry in self._pool:
                if entry.candidate.candidate_id == candidate_id:
                    entry.is_rendered = True
                    entry.is_published_for_render = True
                    break

    def get_progress_snapshot(self) -> IncrementalProgressSnapshot:
        """Return truthful current counts across transcription, detection, and rendering."""
        with self._lock:
            completed_chunks = len(self._chunks)
            remaining_chunks = max(0, self.total_chunks - completed_chunks)
            accepted = len(self._pool)
            rejected = sum(self._rejected_counts.values())
            awaiting_context = sum(1 for e in self._pool if not e.is_finalized)
            ready_for_render = sum(
                1 for e in self._pool if e.is_finalized and not e.is_published_for_render
            )
            rendered = sum(1 for e in self._pool if e.is_rendered)
            return IncrementalProgressSnapshot(
                transcript_chunks_completed=completed_chunks,
                transcript_chunks_remaining=remaining_chunks,
                candidates_detected=self._total_detected_raw,
                candidates_accepted=accepted,
                candidates_rejected=rejected,
                candidates_awaiting_context=awaiting_context,
                candidates_ready_for_rendering=ready_for_render,
                candidates_rendered=rendered,
                duplicates_removed=self._duplicates_removed,
            )

    def finalize(self) -> ClipSelectionResult:
        """
        Perform final global pass after all chunks complete, promote all remaining
        provisional candidates, apply global diversity & requested_count selection,
        and return a ClipSelectionResult.
        """
        with self._lock:
            self._finalized = True
            for entry in self._pool:
                entry.is_finalized = True

            # Ensure already-published/rendered clips stay preserved without duplicates,
            # while filling remaining slots from the highest-ranked pool candidates.
            all_candidates = [e.candidate for e in self._pool]
            selection = select_final_clips(
                all_candidates,
                requested_count=self.requested_count,
                min_quality_score=self.min_quality_score,
                max_overlap_ratio=self.max_overlap_ratio,
            )

            # Guarantee any already-rendered candidates are not orphaned if they qualified
            selected_ids = {c.candidate_id for c in selection.selected_candidates}
            rendered_entries = [
                e for e in self._pool if e.is_rendered and e.candidate.candidate_id not in selected_ids
            ]
            if rendered_entries:
                combined = list(selection.selected_candidates)
                for re_entry in rendered_entries:
                    if len(combined) < self.requested_count:
                        combined.append(re_entry.candidate)
                selection = ClipSelectionResult(
                    requested_count=selection.requested_count,
                    actual_count=len(combined),
                    fulfilled=len(combined) >= self.requested_count,
                    selected_candidates=combined,
                    rejected_counts=dict(self._rejected_counts),
                    selection_metadata={
                        **selection.selection_metadata,
                        "incremental_stats": self.get_progress_snapshot().to_dict(),
                        "total_detection_time_seconds": round(self._total_detection_time, 4),
                    },
                )
            else:
                selection.rejected_counts = dict(self._rejected_counts)
                selection.selection_metadata["incremental_stats"] = (
                    self.get_progress_snapshot().to_dict()
                )
                selection.selection_metadata["total_detection_time_seconds"] = round(
                    self._total_detection_time, 4
                )

            return selection
