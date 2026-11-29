"""
Transcription Profile System & Hardware-Aware Defaults (Phase 8.2C).

Provides three calibrated local-first profiles (`fast`, `balanced`, `accurate`)
plus `custom` (honoring raw WHISPER_* settings), tuned for Intel i5 13th Gen /
16 GB RAM CPU INT8 execution without oversubscription.
"""

from dataclasses import dataclass
from enum import Enum
import os
from typing import Dict, Optional


class TranscriptionProfileName(str, Enum):
    FAST = "fast"
    BALANCED = "balanced"
    ACCURATE = "accurate"
    CUSTOM = "custom"


@dataclass(frozen=True)
class TranscriptionProfileConfig:
    """Resolved inference and concurrency parameters for Faster-Whisper."""

    name: TranscriptionProfileName
    model_size: str
    compute_type: str
    beam_size: int
    best_of: int
    vad_filter: bool
    condition_on_previous_text: bool
    cpu_threads: int
    chunk_concurrency: int


BUILTIN_PROFILES: Dict[TranscriptionProfileName, TranscriptionProfileConfig] = {
    TranscriptionProfileName.FAST: TranscriptionProfileConfig(
        name=TranscriptionProfileName.FAST,
        model_size="tiny",
        compute_type="int8",
        beam_size=1,
        best_of=1,
        vad_filter=True,
        condition_on_previous_text=True,
        cpu_threads=4,
        chunk_concurrency=2,
    ),
    TranscriptionProfileName.BALANCED: TranscriptionProfileConfig(
        name=TranscriptionProfileName.BALANCED,
        model_size="base",
        compute_type="int8",
        beam_size=1,
        best_of=1,
        vad_filter=True,
        condition_on_previous_text=True,
        cpu_threads=4,
        chunk_concurrency=2,
    ),
    TranscriptionProfileName.ACCURATE: TranscriptionProfileConfig(
        name=TranscriptionProfileName.ACCURATE,
        model_size="small",
        compute_type="int8",
        beam_size=2,
        best_of=2,
        vad_filter=True,
        condition_on_previous_text=True,
        cpu_threads=4,
        chunk_concurrency=2,
    ),
}


def detect_recommended_profile() -> TranscriptionProfileName:
    """
    Select a safe default profile based on logical CPU count.
    - >= 8 logical CPUs: 'balanced' (base INT8, 4 threads x 2 chunks = 8 threads)
    - < 8 logical CPUs: 'balanced' with safe thread clamping handled at resolution
    """
    cpus = os.cpu_count() or 4
    if cpus >= 8:
        return TranscriptionProfileName.BALANCED
    return TranscriptionProfileName.BALANCED


def resolve_transcription_profile(
    profile_name: Optional[str] = None,
    *,
    fallback_model_size: str = "base",
    fallback_compute_type: str = "int8",
    fallback_beam_size: int = 1,
    fallback_best_of: int = 1,
    fallback_vad_filter: bool = True,
    fallback_condition_on_previous_text: bool = True,
    fallback_cpu_threads: int = 4,
    fallback_chunk_concurrency: int = 2,
) -> TranscriptionProfileConfig:
    """
    Resolve an explicit profile name or hardware-recommended default into a
    validated TranscriptionProfileConfig, clamping threads safely to local CPU count.
    """
    raw = (profile_name or "").strip().lower()
    if not raw:
        chosen = detect_recommended_profile()
    else:
        try:
            chosen = TranscriptionProfileName(raw)
        except ValueError as exc:
            valid = ", ".join(p.value for p in TranscriptionProfileName)
            raise ValueError(
                f"Unsupported transcription profile '{profile_name}'. Valid options: {valid}."
            ) from exc

    logical_cpus = max(1, os.cpu_count() or 4)

    if chosen == TranscriptionProfileName.CUSTOM:
        conc = max(1, min(fallback_chunk_concurrency, logical_cpus))
        max_threads_per_worker = max(1, logical_cpus // conc)
        threads = (
            min(fallback_cpu_threads, max_threads_per_worker)
            if fallback_cpu_threads > 0
            else min(4, max_threads_per_worker)
        )
        return TranscriptionProfileConfig(
            name=TranscriptionProfileName.CUSTOM,
            model_size=fallback_model_size,
            compute_type=fallback_compute_type,
            beam_size=max(1, fallback_beam_size),
            best_of=max(1, fallback_best_of),
            vad_filter=fallback_vad_filter,
            condition_on_previous_text=fallback_condition_on_previous_text,
            cpu_threads=threads,
            chunk_concurrency=conc,
        )

    base_cfg = BUILTIN_PROFILES[chosen]
    conc = max(1, min(base_cfg.chunk_concurrency, logical_cpus))
    max_threads_per_worker = max(1, logical_cpus // conc)
    safe_threads = min(base_cfg.cpu_threads, max_threads_per_worker)

    return TranscriptionProfileConfig(
        name=base_cfg.name,
        model_size=base_cfg.model_size,
        compute_type=base_cfg.compute_type,
        beam_size=base_cfg.beam_size,
        best_of=base_cfg.best_of,
        vad_filter=base_cfg.vad_filter,
        condition_on_previous_text=base_cfg.condition_on_previous_text,
        cpu_threads=safe_threads,
        chunk_concurrency=conc,
    )
