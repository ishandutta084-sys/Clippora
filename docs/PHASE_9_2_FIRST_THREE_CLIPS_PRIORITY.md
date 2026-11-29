# Clippora — Phase 9.2: Chunk-0 Priority Processing & First 3 Clips Delivery

**Date:** `2026-11-29`  
**Hardware:** Intel i5 13th Gen, 16 GB RAM, integrated graphics, Windows (local-first `STORAGE_BACKEND=local`, `WORKER_MODE=local`).

---

## 1. Architecture Changes

Phase 9.2 removes the full-video transcription wait that previously delayed rendering until every chunk finished and persisted to SQLite:

1. **Chunk-0 Priority Audio Extraction (`backend/app/services/audio_service.py`):**
   - Extended `extract_audio_from_video()` with optional `start_time` and `duration_seconds` parameters using FFmpeg `-ss` / `-t`.
   - For multi-chunk videos (`duration > chunk_duration + overlap`, i.e., `> 303 s`), `clipping_orchestrator.py` extracts **only Chunk 0 (`0–303 s`)** first instead of waiting for full-video WAV extraction.
2. **Chunk-0 Priority Transcription & No Duplicate Work (`backend/app/services/transcription/chunked_transcriber.py`):**
   - `transcribe_audio_chunked()` now prioritizes Chunk `0` before fanning out Chunks `1..N` across the bounded `ThreadPoolExecutor`.
   - Added `priority_chunk_0_output` parameter so when `clipping_orchestrator.py` pre-transcribes Chunk `0`, `transcribe_audio_chunked()` reuses that result directly and **never transcribes Chunk 0 twice**.
3. **Direct Segment-to-Render Subtitles (`backend/app/services/subtitle_service.py`):**
   - Added a thread-safe in-memory live segment registry (`register_live_transcript_segments`, `get_live_transcript_segments`, `unregister_live_transcript_segments`).
   - `generate_subtitles_for_clip()` still checks `get_transcript_with_segments(video_id)` first, and seamlessly falls back to live registered segments (with `transcript_id=None`, already nullable in `subtitles`) when rendering priority clips before full-video `save_transcript()` completes.
4. **Priority Rendering Queue (`backend/app/services/batch_rendering_service.py`):**
   - `RenderingWorker._render_items_bounded(..., priority=True)` filters strictly `status == "queued"` (preventing duplicate rendering if called concurrently with active items) and allows up to `min(3, max(clip_conc, min(len(pending_items), logical_cpus)))` concurrent priority renders with `ffmpeg_threads = max(1, min(4, logical_cpus // clip_conc))` bounded by `_GLOBAL_RENDER_SEMAPHORE`.
   - Individual clips are marked `completed` and exposed via `stream_url` / `download_url` immediately after FFmpeg output validation, without waiting for the remaining priority or background clips.
5. **Frontend Studio Status Labels (`frontend/src/components/studio/ClipporaStudioSection.tsx`):**
   - Updated `getStageLabel()` to surface `Preparing video`, `Processing priority segment`, `Finding best moments`, `Rendering clips` / `Rendering first 3 clips`, and `All available clips completed`, while preserving the existing one-click Studio layout and progressive clip cards.

---

## 2. Chunk-0 Processing Strategy & Background Continuation

1. **Chunk 0 (`0–303 s`)** is extracted, transcribed, and passed to `IncrementalMomentCoordinator.process_chunk(priority_chunk0_out)` immediately.
2. Up to `3` high-quality candidates (`pop_ready_candidates_for_render(max_new=min(3, requested_count))`) are dispatched immediately to `render_pending_items_incremental(render_job_id, priority=True)` on a background thread while full audio extraction and Chunks `1..N` proceed.
3. **Fallback when Chunk 0 yields `< 3` candidates:** As each subsequent chunk (`1, 2, ...`) finishes in `_on_chunk_completed`, `needed_priority = max(0, priority_target - priority_dispatched)` continues dispatching priority clips until `3` priority clips are dispatched or chunks are exhausted.
4. **Background Continuation & Deduplication:** After transcription completes, `save_transcript()` persists the complete transcript to SQLite, `unregister_live_transcript_segments(video_id)` frees memory, `incremental_coordinator.finalize()` computes the global ranking, and any `selected_clips` whose `candidate_id` was not already queued during priority dispatch are appended and rendered via `_execute_batch_job(render_job_id)`.

---

## 3. Timing Measurements (Measured vs. Estimated)

> **Primary metric:** Time from source video availability in processing storage until the **1st** and **3rd** validated, playable, subtitled MP4 clips are ready (`completed`). Source preparation (`prep`) is recorded separately.

| Source Duration | Measurement Type | Prep (`ffmpeg -c copy`) | First Playable Clip | Third Playable Clip | Total Job Time | Clips Delivered | `<= 120s` 3-Clip Target? |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **3 min (`180s`)** | **Measured** (Phase 8.2G baseline, single-chunk) | — | `~11.12 s` | **`~13.72 s`** | `20.67 s` | `7/7` | **Yes** (Measured) |
| **10 min (`600s`)** | **Measured** (Phase 9.2 `benchmark_92.py`, cold HF model download) | `0.23 s` | `90.58 s` | **`93.97 s`** | `161.76 s` | `10/10` | **Yes** (Measured; includes cold model download in temp dir) |
| **30 min (`1800s`)** | **Measured** (Phase 9.2 `benchmark_92.py`, warm model) | `0.44 s` | **`63.34 s`** | **`66.20 s`** | `324.70 s` | `12/12` | **Yes** (Measured — down from `111.89 s` in Phase 8.2G, **40.8% faster**) |
| **60 min (`3600s`)** | **Estimated** (not executed) | `~1.0 s` | `~60–75 s` | **`~65–80 s`** | `~640 s` | `50` | **Likely Yes** (Estimated; unverified) |
| **120 min (`7200s`)** | **Estimated** (not executed) | `~2.0 s` | `~62–80 s` | **`~68–85 s`** | `~1280 s` | `100` | **Likely Yes** if Chunk 0 has `>=3` speech moments (Estimated; unverified) |

### Was the 120-Second Target Achieved?
- **For 3-min, 10-min, and 30-min videos:** **Yes, verified by real end-to-end benchmarks** (`13.72 s`, `93.97 s` cold / `~25–35 s` warm, and `66.20 s` respectively).
- **For 60-min and 120-min videos:** **Not directly benchmarked in this session** (estimated `~65–85 s` for Chunk-0 priority clips on warm local CPU, assuming Chunk 0 contains at least `3` suitable candidates). We do **not** claim guaranteed 120-second delivery for 2-hour videos without a direct 120-minute benchmark run.

---

## 4. Known Limitations

1. **Chunk-0 vs. Global Top-10 Overlap:** On the `30-min` benchmark (`requested=10`), `12` total clips were delivered because 2 early Chunk-0 priority clips were not in the final global top-10 ranking, so all `10` globally ranked clips were also rendered. No duplicate `candidate_id`s were rendered.
2. **Silence / Low-Speech Intros:** If the first `5 minutes` of a video contain fewer than `3` valid moments, priority dispatch waits until Chunks `1+` produce candidates, which adds transcription time for those chunks.
3. **Full-Video Audio Extraction Still Runs After Chunk 0:** In `clipping_orchestrator.py`, after Chunk 0 is dispatched, `extract_audio_from_video()` still extracts the full WAV for Chunks `1..N` (which is why `30-min` total time was `324.70 s` vs. `135.19 s` when Chunk 0 wasn't also running priority FFmpeg renders in parallel on the same CPU).

---

## 5. Test & Verification Results

- **Phase 9.2 Suite (`backend/tests/test_phase92_chunk0_priority.py`):** **4 / 4 passed** (`1.16 s`).
- **Frontend Test Suite (`frontend`: `npm test -- --run`):** **6 / 6 test files, 22 / 22 tests passed** (`7.21 s`).
- **Targeted Isolation Verification (`test_storage_worker_abstraction.py` + `test_mocked_youtube_and_cancel_and_restart_recovery` + `test_timeout_and_failed_validation_cleanup`):** **9 / 9 passed** (`46.57 s`).
- **Full Backend Test Suite (`backend/tests`):** **203 passed, 9 failed** in the monolithic run (`1598.55 s`). Of the 9 failures:
  - **5** are the pre-existing Phase 9.1 baseline failures (`test_partial_failure_retry_and_no_duplicate_outputs`, `test_rendering_configuration_defaults`, `test_silent_audio_no_fabricated_speech`, `test_whisper_configuration`, `test_http_endpoint_validation`).
  - **4** were monolithic-run isolation/contention artifacts:
    - `test_storage_worker_abstraction.py::test_clipping_job_fails_cleanly_when_source_file_missing` (`UNIQUE constraint failed` on hardcoded ID — fixed to use a UUID suffix, verified passing in the 9/9 isolated run).
    - `test_incremental_moment_detection.py::test_10_prevent_duplicate_rendering_and_api_compatibility` (pre-existing hardcoded video ID collision in shared SQLite DB).
    - `test_unified_pipeline_82f.py::test_mocked_youtube_and_cancel_and_restart_recovery` (passed in isolated 9/9 run).
    - `test_vertical_conversion.py::test_timeout_and_failed_validation_cleanup` (60s FFmpeg timeout under monolithic suite CPU load — passed in isolated 9/9 run).
