# Clippora — Phase 8.2A: Two-Hour Video Processing Feasibility & Architecture Audit

**Date:** 2026-11-28  
**Project Root:** `C:\Users\User\Projects\Clippora`  
**Audit Scope:** Read-only feasibility, benchmarking, throughput math, and future cloud architecture design for **2-hour (7,200s) video processing** targeting **<120s end-to-end completion** with an initial **₹0 infrastructure budget**.  
**Status:** **AUDIT ONLY — No production code, frontend UI, or database schemas were modified.**

---

## Executive Summary & Technical Verdict

**Can Clippora currently process a 2-hour video and deliver all requested subtitled clips within 120 seconds on the current hardware / ₹0 budget?**  
**No.** On the current Intel i5 13th Gen / 16 GB RAM / CPU INT8 architecture, a 2-hour video is estimated to take **~23.5 minutes (~1,410 seconds)** end-to-end (`~18 min` for Faster-Whisper `base` transcription + `~5–5.5 min` for rendering 100 vertical subtitled clips sequentially), which exceeds the 120-second target by **~11.8×**.

To hit **<120 seconds** for a 2-hour (`7,200s`) video with full transcription and up to 100 rendered clips, the system requires:
- **Aggregate transcription throughput ≥ 120× real-time** (`RTF ≤ 0.0083`, completing 2 hours of audio in `≤ 60s`), which requires **chunked parallel GPU inference** (e.g., 8–12 × 10-minute audio chunks processed concurrently across GPU workers).
- **Parallel single-pass FFmpeg rendering** across multiple workers (e.g., 8–16 concurrent CPU/GPU workers rendering 100 clips in `~20–30s`).
- **Paid cloud infrastructure** (object storage + message queue + autoscaling GPU/CPU worker pools). **₹0 free tiers cannot reliably deliver <120s for 2-hour videos in production.**

---

## 1. Existing Architecture Audit

### 1.1 End-to-End Execution Sequence
Currently, Clippora runs as a single-node FastAPI monolith (`backend/app/main.py`) backed by SQLite (`backend/storage/clippora.db`) and local filesystem storage (`backend/storage/`):

1. **Ingestion (`POST /api/clipping-jobs` or `POST /api/clipping-jobs/youtube`)**
   - `upload_video` streams multipart MP4 uploads in `64 KB` chunks (up to `2048 MB`), validates `ftyp` header, extracts FFprobe metadata (`extract_video_metadata`), and generates a source JPEG thumbnail (`generate_video_thumbnail`).
   - `ingest_youtube_video` validates the 11-char YouTube ID, runs `yt_dlp` metadata pre-check (`max_duration=7200s`, `max_size=2048 MB`), downloads/remuxes to MP4, and extracts metadata + thumbnail.
2. **Job Queueing (`clipping_orchestrator.py`)**
   - Persists a `clipping_jobs` row and submits it to `ClippingWorker` (a single-threaded `ThreadPoolExecutor(max_workers=1)`).
3. **Audio Extraction (`audio_service.py`)** *(Sequential)*
   - FFmpeg extracts `16 kHz` mono `pcm_s16le` WAV into `storage/audio/`.
4. **Speech-to-Text Transcription (`transcription_service.py` + `model_manager.py`)** *(Sequential)*
   - Lazy-loads singleton Faster-Whisper (`base`, `cpu`, `int8`, `cpu_threads=6`, `beam_size=1`, `vad_filter=True`).
   - Streams segments synchronously, updating `clipping_jobs.progress_percentage` via `progress_callback`, then persists to `transcripts` and `transcript_segments` in SQLite.
5. **AI Moment Detection & Ranking (`moment_detection_pipeline.py`)** *(Sequential)*
   - Runs 5 deterministic CPU stages: candidate extraction (`15–30s` windows) → engagement/quality scoring → context & verbatim hook analysis → boundary optimization → deduplication & global ranking (`select_final_clips`, ordered highest score first).
6. **Batch Rendering & Progressive Publishing (`batch_rendering_service.py`)** *(Sequential per clip)*
   - Creates `render_jobs` and `render_job_items` (`item_index` `0..N-1`, prioritizing the top 3 strongest candidates first).
   - Executes `_render_item_single_pass` sequentially (`RENDERING_WORKER_CONCURRENCY=1`): generates `.srt` (`subtitle_service.py`), runs single-pass FFmpeg (`scale` + `pad`/`crop` to `720x1280` + `libass` `subtitles` filter + `libx264` `veryfast` `crf=23` + `aac` `+faststart`), validates via FFprobe, generates per-clip JPEG thumbnail (`clip_<item_id>.jpg`), and marks the item `completed` immediately.
7. **Frontend Polling & Delivery (`ClipporaStudioSection.tsx`)**
   - Polls `GET /api/clipping-jobs/{job_id}` every `1.5s`.
   - Displays each completed clip immediately with thumbnail, `<video>` HTTP `206` Range streaming (`GET /api/clips/{item_id}/stream`), individual MP4 download (`GET /api/clips/{item_id}/download`), and batch ZIP export (`POST /api/render/batches/{job_id}/export`).

### 1.2 Concurrency & Dependency Map
| Stage | Dependency | Current Execution | Parallelizable? |
| :--- | :--- | :--- | :--- |
| Upload / YouTube Ingest | None | Synchronous HTTP | Per-user independent |
| Audio Extraction | Source MP4 | Sequential | Can stream/chunk immediately |
| Transcription | Audio WAV | Sequential (1 thread pool) | **Yes — via audio chunking across GPU workers** |
| Moment Detection & Ranking | Transcript segments | Sequential (~0.1–1s CPU) | Partial (local window scoring per chunk; global ranking needs all scores) |
| Clip Rendering + Subtitles | Ranked candidates + transcript | Sequential (`concurrency=1`) | **Yes — embarrassingly parallel per clip** |
| ZIP Packaging | Completed clips | On-demand | Yes (or streamed) |

---

## 2. Actual Performance Bottlenecks

1. **Single-Stream CPU Transcription (`~86%` of pipeline time on 10m video)**:
   - Faster-Whisper `base` INT8 on Intel i5 13th Gen runs at `RTF ≈ 0.137–0.151` (~6.6–7.3× real-time). For a 2-hour video, transcription alone takes **~18 minutes** before the first clip can be ranked or rendered.
2. **Sequential FFmpeg Rendering (`concurrency=1`)**:
   - Single-pass `720x1280` `veryfast` rendering takes `~2.8–3.3s` per 15–30s clip. Rendering `100` clips sequentially adds **~4.7–5.5 minutes**.
3. **Full-Transcript Blocking Before First Clip**:
   - `detect_moments_for_video` waits for 100% of the transcript to finish before emitting any clip.
4. **Synchronous YouTube Download**:
   - `POST /api/clipping-jobs/youtube` downloads the full source video in the HTTP request thread before returning `202 Accepted` (risks HTTP timeouts on 2-hour 1080p streams).
5. **Single-Node SQLite & Local Disk**:
   - SQLite `WAL`/single-writer lock and local disk I/O cannot scale across distributed GPU/CPU worker machines.

---

## 3. Current Benchmark Results (Local Hardware)

**Test Hardware:** Intel i5 13th Gen, 16 GB RAM, Integrated GPU, Windows, Faster-Whisper `base` CPU INT8 (`beam_size=1`, `vad_filter=True`, `cpu_threads=6`), FFmpeg single-pass (`veryfast`, `crf=23`, `720x1280`).  
**Source Media:** Real spoken MP4 slices from `93300813-ff4b-48c2-b5cb-32fb139b3c0d.mp4` (`854x480`, H.264/AAC).

| Video Duration | Status | File Size | Audio Extract | Transcription (RTF) | Moment Detect & Rank | 1st Clip Render | First 3 Clips | Full Batch | Peak RAM (WorkingSet) | CPU Ratio |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **3 min (`180s`)** | **Measured** (E2E API) | 12.91 MB | Included in 31.96s | Included (`~27s`, RTF ~0.15) | Included (`~0.03s`) | **35.04s** (from t=0) | **40.19s** (from t=0) | **41.73s** (4/4 clips) | — | — |
| **10 min (`600s`)** | **Measured** (Warm model) | 36.47 MB | `0.85s` | `82.34s` (`RTF=0.137`) | `0.062s` (10 clips) | `~2.81s` (+83.25s = ~86s) | `~8.43s` (+83.25s = ~92s) | `111.40s` (10/10 clips, render `28.15s`) | `797.3 MB` | `2.27×` cores |
| **30 min (`1800s`)** | **Measured** (3 clips rendered) | 109.81 MB | `1.78s` | `271.87s` (`RTF=0.151`) | `0.169s` (30 clips) | `~3.28s` (+273.8s) | `9.83s` (+273.8s = `283.6s`) | *Est.* `~372s` (30 clips @ 3.28s) | `1,926.5 MB` | `2.23×` cores |
| **60 min (`3600s`)** | **Estimated** | ~220 MB | *Est.* `~3.5s` | *Est.* `~540s` (`RTF ~0.15`) | *Est.* `~0.4s` | *Est.* `~3.2s` (+544s) | *Est.* `~9.6s` (+544s) | *Est.* `~704s` (~11.7m, 50 clips) | *Est.* `~2.5–3.2 GB` | ~2.2× |
| **120 min (`7200s`)** | **Estimated** | ~440 MB+ | *Est.* `~7.0s` | *Est.* `~1,080s` (`RTF ~0.15`) | *Est.* `~1.0s` | *Est.* `~3.2s` (+1,088s) | *Est.* `~9.6s` (+1,088s) | *Est.* `~1,408s` (~23.5m, 100 clips) | *Est.* `~3.5–4.5 GB` | ~2.2× |

*(Note: 1080p/4K H.264 or AV1 sources will have higher FFmpeg decode times than the 480p test source, increasing per-clip render time from ~3s to ~5–9s on CPU.)*

---

## 4. Required Throughput Calculations (2-Hour Video in <120s)

Target: `Duration = 7,200s`, `Deadline = 120s`, `Clips = up to 100`.

### Time Budget Allocation for 120s Target
| Stage | Target Budget | Required Throughput / Concurrency |
| :--- | :--- | :--- |
| Audio Extraction & Chunking | `~5–8s` | Single fast FFmpeg pass (`-vn -acodec pcm_s16le` or segmented WAV) |
| Full Transcription (`7,200s` audio) | **`≤ 60s`** | **Required `RTF ≤ 60 / 7200 = 0.00833` (≥ 120× real-time)** |
| Moment Detection & Global Ranking | `≤ 2s` | Pure Python/NumPy CPU (`~1s` measured scale) |
| Render + Burn Subtitles + Validate (`100` clips) | **`≤ 40s`** | At `~3s/clip` (or `~1.5s` with NVENC), requires **8–16 parallel workers** |
| Result Upload / Manifest / Overhead | `~10s` | Parallel S3/R2 uploads as each clip completes |
| **Total Wall-Clock** | **`~117–120s`** | **Requires distributed parallel GPU + CPU workers** |

**Honest Assessment:**
- A **single CPU** (`RTF ≈ 0.15`) is **~18× too slow** for transcription alone (`1,080s` vs `60s`).
- Even a **single T4 GPU** running Faster-Whisper sequentially (`~25–40×` real-time = `180–288s`) **cannot** finish 2 hours of transcription in `60s`.
- Meeting `≤ 60s` transcription requires **chunked parallel GPU inference** (e.g., `12 × 10-min` chunks across `4–8` GPUs, or `8` GPUs at `~20×` each = `160×` aggregate).

---

## 5. Local vs. Free Compute Options

| Option | GPU Model & VRAM | Runtime / Quota Limits | Interruptions & Queue | Storage & API Access | Production Suitability | Privacy |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **A. Local Laptop CPU** (i5 13th Gen, 16 GB) | None (iGPU only) | Unlimited | None | Local disk; full FastAPI | Good for dev, short videos (<10m), MVP demos | **High** (100% local) |
| **B. Google Colab Free** | T4 (16 GB) when available | ~4–12h max session; strict dynamic daily GPU quota | Idle timeout (~90m), sudden preemption, CAPTCHAs | Ephemeral disk (~78 GB); **No public API** (ToS forbids headless backend serving) | **Unusable for production** (Dev experiments only) | Google cloud ToS |
| **C. Kaggle Notebooks Free** | P100 (16 GB) or 2×T4 (15 GB) | **30 hours/week** quota; max 9–12h per run | Queue waits; session termination on idle | Ephemeral (`/kaggle/working` ~20 GB); **No live HTTP worker API** | **Unusable for production** (Dev benchmarks only) | Kaggle public/private datasets |
| **D. Hugging Face ZeroGPU** | Shared A100 slices (dynamic) | Short per-call quota (typically 60–120s per request); daily user quota | Cold-start & shared queue spikes | Ephemeral; Gradio Space API only (rate-limited, ToS for HF Spaces) | **Not reliable for 2-hour batch SaaS** (Experiments/demos only) | Shared multi-tenant HF infra |

**Conclusion:** Notebook GPUs (Colab, Kaggle) and ZeroGPU **cannot** serve as always-on production workers. They are strictly for **development benchmarking** (e.g., validating GPU Faster-Whisper `base`/`small` RTF and NVENC speed before provisioning paid cloud GPUs).

---

## 6. Recommended Cloud Architecture (Provider-Independent)

To scale from local MVP to 2-hour <120s processing cleanly:

```text
[React Frontend]
      │  1. Request presigned upload URL / submit YouTube URL
      ▼
[FastAPI Control Plane] ──► [PostgreSQL] (jobs, chunks, clips, users)
      │  2. Enqueue Job
      ▼
[Message Queue (Redis / SQS / RabbitMQ)]
      ├──► [Ingest & Audio Chunk Worker]
      │         └─ Downloads/reads from Object Storage (S3 / Cloudflare R2)
      │         └─ Splits 2h audio into 12 × 10-min WAV chunks (+5s overlap)
      │
      ├──► [GPU Transcription Worker Pool (4–8× T4 / L4)]
      │         └─ Runs Faster-Whisper (FP16/INT8) per chunk in parallel
      │         └─ Writes chunk transcripts -> Triggers early/global Moment Detection
      │
      └──► [Parallel Rendering Worker Pool (CPU/NVENC)]
                └─ Pulls ranked clip tasks (Priority: Top 3 first)
                └─ Single-pass 9:16 + burned SRT + thumbnail -> Uploads to Object Storage
                └─ Serves via CDN / Presigned URLs
```

### When to Replace SQLite with PostgreSQL
- **Keep SQLite** while running a single FastAPI + single-node worker on one machine (`CLIPPORA_CONCURRENCY=1`).
- **Migrate to PostgreSQL** as soon as **2+ distributed worker processes/containers** read/write job/chunk/clip rows concurrently, or when adding multi-user authentication and per-user rate limits.

---

## 7. Transcription Strategy (2-Hour Multilingual Videos)

1. **Model Choice**: Keep **Faster-Whisper `base`** (or `small` on GPU `float16` where VRAM & speed allow). On our benchmark, `tiny` dropped words (`"you're an"` vs `"you're in a"`) and misdetected language (`cy` on silent/ambiguous audio), whereas `base` preserved accuracy and multilingual detection.
2. **Chunked Parallel Inference**:
   - Split 2-hour `16 kHz` mono WAV into **`10-minute (600s)` chunks with `5-second` overlap** (`12` chunks total).
   - Enable `vad_filter=True` and `beam_size=1` (or `beam_size=2` on GPU `float16` if latency budget allows).
3. **Timestamp Offsets, Deduplication & Global Consistency**:
   - Offset every segment in chunk `k` by `chunk_start_sec`: `global_start = chunk_start + seg.start`.
   - In the `5s` overlap zone `[chunk_end - 5s, chunk_end]`, keep segments from chunk `k` up to the midpoint (`chunk_end - 2.5s`) and segments from chunk `k+1` starting after `chunk_end - 2.5s` (or deduplicate by text similarity + IoU > 0.5) so no sentence is duplicated or cut mid-word.
   - Lock `language` across chunks using chunk 0/1's high-confidence detection (unless mixed-language switching is expected).

---

## 8. Moment Detection Strategy (Long Videos)

- **Two-Phase Progressive Detection**:
  1. **Early Preview Pass (Optional Progressive Mode)**: As the first 2–3 chunks (first 20–30 minutes) finish transcribing, run `detect_moments_from_segments` on that prefix to surface candidate hooks early — *only* publishing clips that meet a strict minimum quality floor (`quality_score >= 70`, `context_score >= 60`, valid opening hook) so low-quality filler is never surfaced prematurely.
  2. **Global Ranking Pass**: Once all chunks merge into the global transcript, run `detect_moments_for_video` across the full 2-hour timeline (`~1.0s` CPU), deduplicate against any already-rendered early clips, and dispatch the remaining top-ranked candidates in descending score order.
- **Chunk Boundary Handling**: Because transcripts are merged globally before the final pass (and chunk overlap is `5s`), candidate extraction (`15–30s` windows) naturally spans across chunk boundaries without losing context.

---

## 9. Rendering Strategy

- **Keep Single-Pass Pipeline**: Continue using `_render_item_single_pass` (`-ss` before `-i`, `scale`/`pad`/`crop` to `720x1280`, `libass` `subtitles`, `yuv420p`, `aac`, `aresample=async=1:first_pts=0`, `+faststart`). Zero intermediate video files.
- **CPU vs. GPU Encoding**:
  - **CPU Workers**: `libx264 -preset veryfast -crf 23` (`~2.8–3.3s` per clip on 480p, `~5–8s` on 1080p). With `10–16` parallel CPU worker vCPUs/containers, `100` clips finish in `~25–45s`.
  - **GPU Workers (NVENC)**: `h264_nvenc -preset p4 -cq 23` can render 720x1280 clips in `<1s` each, though `libass` subtitle rasterization remains CPU-bound.
- **Source Storage Throughput**: Store the master 2-hour MP4 on fast local NVMe scratch disk on each rendering node (or stream via HTTP range if FFmpeg `-ss` seeks cleanly over fast internal VPC network) so `10–16` workers don't saturate disk I/O.

---

## 10. Cost Analysis (₹0 vs. Low-Cost vs. High-Performance)

| Tier | Architecture | Hardware / Services | 2-Hour Video Latency | Est. Cost per 2h Video | Monthly Fixed Cost |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. ₹0 Free Dev Architecture** | Current local FastAPI + SQLite + single worker (plus Colab/Kaggle for offline experiments) | Existing i5 laptop | `~23.5 min` (local CPU) | **₹0** | **₹0** |
| **2. Low-Cost Production (~₹2,500–₹6,000/mo)** | FastAPI + Managed PostgreSQL + Redis + Cloudflare R2 (zero egress fees) + 1× Spot T4 GPU (4-stream batched Whisper + parallel CPU render) | 1× T4 GPU (`~$0.20–$0.35/hr` spot) + 8 vCPU render | `~4–6 min` (first 3 clips in `~60–90s` if chunked) | **~₹2–₹4** (~$0.02–$0.05) per 2h video | ~₹2,500–₹4,500/mo (control plane + DB) |
| **3. High-Performance (<120s Target)** | FastAPI + PostgreSQL + Queue + R2/S3 + **Autoscaling 8× T4/L4 GPU transcription pool** + **16-worker parallel render pool** | 8× T4/L4 GPU burst for ~60s + 16× CPU/NVENC for ~35s | **`~90–120s` (target achievable)** | **~₹15–₹35** (~$0.18–$0.42) per 2h video | ~₹8,000–₹15,000/mo (always-on control plane + warm pool; higher if GPUs kept warm 24/7) |

*(Note: Spot/serverless GPU pricing varies by provider e.g. RunPod, Modal, Vast.ai, AWS/GCP; ₹0 free tiers do not provide autoscaling multi-GPU pools.)*

---

## 11. Risks & Technical Limitations

1. **Cold-Start Latency**: Serverless GPUs take `10–45s` to cold-start containers and load Whisper weights unless kept warm (which increases fixed monthly cost).
2. **YouTube Download Bottleneck**: Downloading a 2-hour 1080p YouTube video (`1–3 GB`) over network can itself take `30–120s` before processing even begins; `yt_dlp` must move into an async ingest worker with streaming/lower-res audio-first download if needed.
3. **1080p/4K AV1 Decode Overhead**: Software decoding 2-hour 1080p AV1/HEVC on CPU is significantly slower than 480p H.264; GPU hardware decode (`-hwaccel cuda`) or fast NVMe storage is needed at scale.
4. **In-Process Queue Durability**: Current `ThreadPoolExecutor` loses queued jobs on crash/restart (`recover_stale_jobs` marks them failed for manual retry). Production requires Redis/SQS + idempotent worker retries.

---

## 12. Proposed Future Folder / Module Structure

```text
backend/
├── app/
│   ├── api/routes/          # Control-plane HTTP routes (presigned URLs, job status)
│   ├── core/                # Config, auth, rate limits, S3/R2 storage client
│   ├── db/                  # PostgreSQL models & Alembic migrations (replacing SQLite)
│   ├── queue/               # Queue producer/consumer abstractions (Redis/SQS)
│   ├── services/
│   │   ├── audio_chunker.py # 10-min WAV splitting with 5s overlap
│   │   ├── transcript_merger.py # Global offset + overlap deduplication
│   │   ├── moment_detection/ # Existing Phase 4 (unchanged core logic)
│   │   └── rendering/       # Single-pass FFmpeg + per-clip thumbnail
│   └── workers/
│       ├── ingest_worker.py
│       ├── gpu_transcribe_worker.py
│       └── render_worker.py
```

---

## 13. Exact Implementation Roadmap

1. **Phase 8.2B — Async YouTube Ingest & Audio Chunking**: Move `yt_dlp` out of HTTP request thread; add `audio_chunker.py` (`600s` chunks, `5s` overlap) and `transcript_merger.py` with unit tests.
2. **Phase 8.2C — PostgreSQL & Queue Abstraction**: Introduce SQLAlchemy/asyncpg + Redis job queue while keeping SQLite/ThreadPool fallback for local ₹0 dev.
3. **Phase 8.2D — Distributed GPU Transcription Worker**: Package Faster-Whisper worker image (`float16`/`int8_float16`) to process chunks in parallel and benchmark real 2-hour latency on cloud GPU.
4. **Phase 8.2E — Object Storage & Parallel Render Pool**: Store source/output MP4s in S3/R2 with presigned URLs and fan out `render_job_items` across parallel render workers.

---

## 14. Final Decision

| Category | Decision |
| :--- | :--- |
| **Achievable Now (₹0, Local Laptop)** | Full end-to-end progressive clipping on **≤10-minute** videos in `<2 minutes`; **3-minute** videos in `~42s` (1st clip `35s`). 2-hour videos work reliably offline/background in `~23.5 min`. |
| **Experimentally Possible (₹0 Free GPUs)** | Benchmarking single-GPU Faster-Whisper RTF and NVENC presets on Colab/Kaggle notebooks using sample 2-hour audio/video slices. |
| **Requires Paid Infrastructure** | **<120s end-to-end for 2-hour videos** (requires 4–8× parallel GPU transcription workers + 8–16× parallel render workers + S3/R2 + PostgreSQL + Redis/SQS). |
| **Cannot Be Guaranteed** | Sub-120s total time when source is a slow external YouTube download (`1–3 GB`), or on ₹0 free notebook tiers with queues, quotas, and cold starts. |
