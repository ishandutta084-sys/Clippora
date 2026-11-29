# Clippora — Phase 8.2H: Infrastructure Architecture & Free-Tier Validation

**Date checked:** `2026-11-29`  
**Scope:** Research and architecture validation only (₹0 infrastructure budget; no application code modifications, no dependency installs, no cloud provisioning).  
**Product target evaluated:** Support videos up to 2 hours (`7,200 s`), user-selectable `10, 30, 50, or 100` clips, targeting the **first 3 fully rendered, vertical, subtitled, and downloadable clips within 2 minutes (`120 s`)** once source media is available in processing storage, with remaining clips continuing progressively in the background.

---

## 1. Executive Summary

1. **The 2-minute first-3-clips target is NOT guaranteed for 2-hour (`120 min`) videos on ₹0 free-tier CPU or current local pipeline sequencing, but it IS realistically achievable on 10–30 minute videos locally (with early Chunk-0 rendering) and on 60–120 minute videos using GPU-accelerated transcription (e.g., Modal free-tier `$30/mo` Starter credit, subject to card-on-file & monthly cap).**
2. **Current Phase 8.2F/8.2G local baseline (`Intel i5 13th Gen`, `16 GB RAM`, CPU `int8` Faster-Whisper `base`, `RENDERING_CLIP_CONCURRENCY=2`)**:
   - **Measured (uncontended):** 3-min video delivers 3 clips in `~13.72 s` (`20.67 s` total); 10-min video in `~34.93 s` (`52.31 s` total); 30-min video in `~111.89 s` (`135.19 s` total).
   - **Why 30 min is already borderline (`~111.89 s`) and 120 min fails (`~418 s` estimated for first 3 clips):** Under the current Phase 8.2F orchestrator, `batch_rendering_service` does not start until **all** transcript chunks finish (`save_transcript` + `finalize()`). For a 2-hour video, transcription alone takes `~399 s` (`6.65 min`) on local CPU before the first clip even begins rendering.
3. **Key Architectural Unlock — Chunk-0 Early Delivery (Zero Paid Cloud Needed for Architecture):**
   - If the pipeline transcribes **Chunk 0** (first `300 s` = 5 min) with priority, generates subtitles directly from Chunk-0 segments (removing the full-video `get_transcript_with_segments` SQLite wait), and dispatches the top 3 Chunk-0 candidates to `BatchRenderingService` immediately while Chunks 1..N transcribe in the background:
     - **Local CPU estimate:** First 3 clips can complete in **`~22–28 s`** regardless of whether the video is 10 min or 120 min (since Chunk 0 is always 5 min), *provided* Chunk-0 audio extraction (`~8 s` for 120-min MP4) + Chunk-0 transcription (`~14–16 s`) + 3-clip parallel render (`~5–7 s`) are prioritized ahead of remaining chunks.
     - **Caveat:** Early Chunk-0 clips are *locally* top-ranked within the first 5 minutes, not globally top-ranked across the entire 2-hour video; global re-ranking (`RANKING_CANDIDATES`) still applies to clips `4..N`.
4. **Best ₹0 Cloud Stack (Control Plane + Storage + Burst GPU):**
   - **Object Storage:** **Cloudflare R2** (`10 GB-month` free, **$0 egress**) — beats AWS S3 (`5 GB` 12-month only + egress fees) and Supabase Storage (`1 GB` total, **`50 MB` max single file upload cap** on Free plan, unusable for 2-hour videos).
   - **Database & Queue:** **Neon Postgres** (`1 GB` storage, `100 CU-hours/mo` Always Free, scales to zero after 5 min) + **Upstash Redis** (`250 MB`, `500,000 commands/mo`, no card required).
   - **Control Plane API (non-media):** **Render Free** (`512 MB RAM`, `750 hrs/mo`, sleeps after 15 min idle) or **Google Cloud Run** (`2M requests`, `180K vCPU-s/mo` Always Free). Neither free tier can run FFmpeg/Whisper in-process reliably due to RAM (`512 MB`) or timeout/CPU limits.
   - **GPU Transcription / Burst Compute:** **Modal Starter** (`$30/mo` recurring free compute credits, up to `10` concurrent GPUs, **requires payment card on file**). **Google Colab** and **Kaggle** are **disqualified** for production SaaS workers due to idle timeouts, no reliable headless API, and TOS restrictions on unattended server/production hosting.

---

## 2. Provider Comparison Tables

> Legend: **Provider Specs** = published by vendor as of `2026-11-29`. **Estimate** = calculated from Clippora's workload profile.

### 2A. Compute, GPU & Background Workers

| Provider | Free Tier Allowance | Hardware / Limits | Timeout / Sleep Behavior | Card Required? | Commercial Production Suitability |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Local Worker (Dev Machine)** | ₹0 (existing hardware) | Intel i5 13th Gen, 16 GB RAM, iGPU | None (runs as long as host is on) | No | Good for dev & single-user local-first; not multi-tenant SaaS |
| **Modal (Starter Plan)** | **`$30/mo` recurring credits** (`$0/mo` base) | Up to `10` concurrent GPUs (`T4`/`L4`/`A10G`/`A100`), `250` containers | Scales to zero; per-second billing; long-running functions supported | **Yes** (card on file + spend cap required) | **High** (best fit for burst GPU Faster-Whisper + FFmpeg within `$30/mo` cap) |
| **Oracle Cloud (OCI Always Free)** | Always Free (`1,500 OCPU-hrs` + `9,000 GB-hrs/mo`) | Ampere A1 Flex: max **`2 OCPUs` & `12 GB RAM`** total across tenancy (updated from older 4 OCPU / 24 GB) | Always-on VM (no idle sleep); ARM64 architecture | Yes (identity/card verification; strict sign-up availability) | **Medium** for CPU API + light FFmpeg worker; no GPU |
| **Google Cloud Run** | Always Free (`180,000 vCPU-s`, `360,000 GiB-s`, `2M req/mo`) | Serverless containers (`us-central1` / eligible US regions); `1 GB` North America egress/mo | Scales to zero; request timeout caps (up to 60 min max HTTP); cold starts | Yes (GCP billing account) | **Medium** for FastAPI control plane; poor for 2-hr local disk FFmpeg |
| **AWS (EC2 + Lambda + S3)** | **12-month** EC2 `750 hrs/mo` (`t2.micro`/`t3.micro`); **Always Free** Lambda `1M req`, `400K GB-s/mo` | `t2/t3.micro` (`1 GB` RAM); Lambda `15 min` max timeout, `10 GB` max ephemeral | EC2 12-mo expires; Lambda hard `15 min` limit | Yes | **Low** for ₹0 media processing (`1 GB` RAM OOMs on Whisper/FFmpeg) |
| **Render (Free Web Service)** | `750 instance hrs/mo` per workspace | `512 MB RAM`, `0.1 CPU` | **Spins down after 15 min idle**; `~1 min` cold start | Optional for basic web | **API/Frontend only** (`512 MB RAM` cannot run Whisper or HD FFmpeg) |
| **RunPod** | **None** (`$0` free tier) | Community & Secure Cloud GPUs, per-second billing | Pay-as-you-go only | Yes | **Paid scale-out target** (Phase 9+ when revenue funds GPUs) |
| **Google Colab / Kaggle** | Colab: dynamic unguaranteed `T4`; Kaggle: `~30 hrs/wk` (`T4 x2`; `P100` retired `2026-09-15`) | Interactive notebooks; `12 hr` max session | Idle disconnect (`20–60 min`); no background on free Colab | No | **Unsuitable / TOS Risk** — designed for interactive ML/education, prohibits unattended production backend hosting |

### 2B. Object & Media Storage

| Provider | Free Storage | Free Egress / Bandwidth | Free Request / File Size Limits | Over-Quota / Unexpected Cost Risk | Fit for 2-Hour Videos (`1–4 GB` each) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Cloudflare R2** | **`10 GB-month`** Standard | **Unlimited `$0.00` egress** | `1M` Class A + `10M` Class B ops/mo; S3-compatible multipart uploads | `$0.015/GB-mo` storage beyond 10 GB | **Best Fit** (zero egress is critical for video downloads/streaming) |
| **Backblaze B2** | **`10 GB`** Always Free | Free up to **`3×` avg monthly stored data** (or unlimited via Cloudflare/Fastly CDN) | Standard Class A/B/C API calls free; `$0.01/GB` egress above `3×` | Egress fees if direct-downloaded >`3×` without CDN | **Good Backup / Alternative** (pair with Cloudflare CDN if used) |
| **AWS S3** | **`5 GB`** Standard (**12-month trial only**) | Minimal (`100 GB/mo` AWS data transfer out promo) | `20,000` GET + `2,000` PUT/LIST/POST per month | Expires after 12 months; `$0.09/GB` egress afterward | **Poor** (expires + egress fees) |
| **Google Cloud Storage** | **`5 GB-month`** Always Free (US regions) | `1 GB/mo` North America egress | Standard Class A/B monthly free ops | Egress fees (`~$0.12/GB`) beyond `1 GB` | **Poor** (`1 GB` egress exhausted by 1–2 videos) |
| **Supabase Storage** | **`1 GB`** total across buckets | `5 GB` egress/mo | **Max `50 MB` per individual file upload** on Free plan | Project pauses after 7 days inactivity | **Disqualified** (`50 MB` file cap blocks 2-hour source MP4s) |

### 2C. Database & Job Queue

| Provider | Free Plan Limits | Sleep / Pause Policy | Card Required? | Clippora Fit |
| :--- | :--- | :--- | :--- | :--- |
| **SQLite (Local)** | Host disk limit | None | No | Current single-node local engine; cannot share state across distributed cloud workers |
| **Neon Postgres** | **`1 GB` storage**, **`100 CU-hours/mo`**, `5 GB` egress, up to `2 CU` (`8 GB` RAM) | **Scales to zero after 5 min inactivity** (wakes on query in `<1 s`) | No | **Best Free Control-Plane DB** (replaces SQLite when moving to multi-worker cloud) |
| **Supabase Postgres** | **`500 MB` DB**, `5 GB` egress, `50,000 MAUs` | **Pauses entire project after 7 days of inactivity** | No | Acceptable for Auth/DB only, but Neon's `1 GB` + auto-wake is better for workers |
| **Upstash Redis** | **`250 MB` storage**, **`500,000 commands/mo`**, `10 GB` bandwidth, `10,000 cmd/s` max | Never sleeps; `AUTH`/`PING`/`INFO` excluded from command count | **No** | **Best Free Job Queue / Progress Pub-Sub** (BullMQ/ARQ/Celery broker or job state) |

---

## 3. Official Source Links & Verification Dates

All limits above were verified on **`2026-11-29`**:

- **Cloudflare R2 Pricing:** https://developers.cloudflare.com/r2/pricing/ (Checked `2026-11-29`)
- **Backblaze B2 Pricing:** https://www.backblaze.com/cloud-storage/pricing (Checked `2026-11-29`)
- **Modal Pricing (Starter Plan):** https://modal.com/pricing (Checked `2026-11-29`)
- **Neon Pricing (Free Plan):** https://neon.com/pricing (Checked `2026-11-29`)
- **Upstash Redis Pricing:** https://upstash.com/pricing/redis (Checked `2026-11-29`)
- **Supabase Pricing & File Size Limits:** https://supabase.com/pricing and https://supabase.com/docs/guides/storage/uploads/file-limits (Checked `2026-11-29`)
- **Render Free Tier Docs:** https://render.com/docs/free (Checked `2026-11-29`)
- **Google Cloud Free Tier:** https://cloud.google.com/free/docs/free-cloud-features (Checked `2026-11-29`)
- **AWS Free Tier:** https://aws.amazon.com/free/ (Checked `2026-11-29`)
- **Oracle Cloud Always Free Resources:** https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm (Checked `2026-11-29`)
- **Google Colab FAQ:** https://research.google.com/colaboratory/faq.html (Checked `2026-11-29`)
- **Kaggle GPU / Technical Specifications:** https://www.kaggle.com/docs/efficient-gpu-usage (Checked `2026-11-29`)
- **RunPod Pricing:** https://www.runpod.io/pricing (Checked `2026-11-29`)

---

## 4. Free-Tier Limitations & Operational Realities

1. **Trials vs. Permanent Always-Free:**
   - AWS EC2 (`750 hrs/mo`) and AWS S3 (`5 GB`) expire after **12 months**. GCP's `$300` credit expires after **90 days**. Relying on expiring trials forces a migration within year 1.
   - Permanent free tiers suitable for architecture validation: **Cloudflare R2** (`10 GB`), **Neon** (`1 GB`, `100 CU-hrs/mo`), **Upstash** (`250 MB`, `500K cmds/mo`), **Render** (`750 hrs/mo`), **Modal Starter** (`$30/mo` recurring credit, though subject to Modal's plan terms).
2. **Idle Sleep & Cold Starts:**
   - **Render Free** sleeps after `15 min` without inbound HTTP/WS traffic (`~60 s` wake delay) — unacceptable for long-running FFmpeg/Whisper workers, though fine for a low-traffic web API if the frontend expects a cold start.
   - **Neon Free** scales compute to zero after `5 min` idle (`<1 s` wake), which is *beneficial* because it preserves the `100 CU-hours/mo` quota.
   - **Supabase Free** pauses the entire project after `7 days` of zero activity (requires manual dashboard resume).
3. **Upload / Storage / Bandwidth Quotas:**
   - A single 2-hour `1080p` MP4 is typically `1.5–4.0 GB`. **Supabase's `50 MB` free file limit** completely blocks direct video uploads.
   - **Cloudflare R2's `10 GB` free storage** holds only **2–6** full 2-hour source videos simultaneously; aggressive **TTL lifecycle deletion** (e.g., delete raw source after `24h` and rendered clips after `72h`) is mandatory to stay at ₹0.
4. **Card Verification & Hard Spend Caps:**
   - Modal, AWS, GCP, and OCI require a valid credit/debit card for identity/anti-abuse verification even for `$0` usage.
   - **Upstash, Neon, Render, and Supabase** allow starting without a card on their Free tiers.
5. **Commercial & Anti-Abuse Restrictions:**
   - **Google Colab** and **Kaggle** prohibit running unattended backend servers, proxy/tunnel hosting, or multi-account quota farming. Do **not** build Clippora's pipeline on Colab/Kaggle notebooks.

---

## 5. Recommended Architecture (Hybrid ₹0-First, Cloud-Ready)

To achieve **₹0 now** while unlocking **sub-2-minute first-3-clips** and clean horizontal scaling later, adopt a **decoupled Control Plane + Object Storage + Pluggable Worker** architecture:

```mermaid
flowchart LR
    U["1. Frontend (React + Vite)"] -->|"Presigned PUT (Direct Upload)"| R2["5. Cloudflare R2 (10 GB Free, $0 Egress)"]
    U -->|"POST /api/clipping/start & Poll"| API["2. FastAPI Control Plane (Local or Render/Cloud Run)"]
    API -->|"Job & Clip Metadata"| DB["3. Neon Postgres (1 GB Free) / SQLite (Local)"]
    API -->|"Enqueue Job / Progress Events"| Q["4. Upstash Redis (250 MB, 500K cmds/mo)"]
    Q -->|"Pull Job"| W1["6. Transcription Worker (Local CPU or Modal GPU $30/mo credit)"]
    R2 -->|"Stream/Range Fetch Source"| W1
    W1 -->|"Chunk-0 Transcript + Early Top-3"| Q
    W1 -->|"Chunks 1..N Incremental"| Q
    Q -->|"Priority Render Top-3, then 4..N"| W2["7. FFmpeg Render Workers (Local Bounded or Modal CPU)"]
    W2 -->|"Upload Vertical Clips + SRT + Thumbnails"| R2
    U -->|"Presigned GET / CDN Download ($0 Egress)"| R2
```

### Component Mapping

1. **Frontend (`React + Vite + Tailwind`)**: Static build hosted free on **Cloudflare Pages** or **Vercel Hobby**. Uploads directly to **Cloudflare R2** via presigned URL (bypassing API server RAM/timeout limits), then polls job status.
2. **Backend Control Plane (`FastAPI`)**: Runs locally during ₹0 dev or on **Render Free / Google Cloud Run**. Never buffers full 2-hour videos in RAM or runs FFmpeg in-process in cloud mode.
3. **Database (`SQLite` local → `Neon Postgres` cloud)**: Stores `jobs`, `videos`, `transcript_chunks`, `candidates`, and `clips` state.
4. **Job Queue (`Upstash Redis`)**: Separates `transcribe_chunk_0`, `transcribe_chunk_n`, `detect_moments`, and `render_clip` queues with priority lanes (`priority=high` for the first 3 clips).
5. **Object Storage (`Cloudflare R2`)**: Stores uploaded source videos, extracted chunk audio (optional), rendered `720×1280` MP4s, `.srt` files, and thumbnails with `24–72 hr` lifecycle auto-expiry.
6. **Transcription Worker (`Faster-Whisper`)**:
   - **₹0 Local Mode:** Existing CPU `int8` `base` worker (`RTF ~0.045–0.055`).
   - **₹0 Burst Cloud Mode:** **Modal Starter (`$30/mo` free credit)** running Faster-Whisper `small`/`base` on `T4` or `L4` GPU (`~15–30×` faster than local CPU).
7. **Clip Rendering Worker (`FFmpeg`)**:
   - Existing single-pass `720×1280` + burned SRT + thumbnail pipeline (`RENDERING_CLIP_CONCURRENCY=2`, `veryfast`, `crf=23`).
   - Runs on local host (₹0) or Modal CPU containers (`$30/mo` credit pool).
8. **Clip Delivery**: Frontend renders progressive clip cards as soon as each clip's `status=ready` and `r2_presigned_url` is populated.

---

## 6. First-Three-Clips Delivery Strategy (< 2 Minutes)

The Phase 8.2F/8.2G codebase already has incremental moment detection (`IncrementalMomentDetector`), but **two serialization bottlenecks** currently prevent sub-2-minute delivery of the first 3 clips on long videos:

1. **Full-video audio extraction & sequential chunk wait before rendering:** `clipping_orchestrator.py` currently waits for all chunks to finish transcription and calls `save_transcript()` + `finalize()` before invoking `batch_rendering_service.render_clips(...)`.
2. **Subtitle dependency on full SQLite transcript:** `generate_subtitles_for_clip()` queries `get_transcript_with_segments(video_id)` from SQLite, which is only saved after all chunks complete.

### Concrete Pipeline Refactor (for Future Implementation Phase)

1. **Step A — Fast Demux / Chunk-0 Extraction (`~2–8 s`):** Extract Chunk `0` (`0–300 s`, `16 kHz` mono WAV) immediately using `-ss 0 -t 300` without waiting for the rest of the 2-hour audio extraction to finish (or extract Chunk 0 first in `audio_chunking_service`).
2. **Step B — Priority Chunk-0 Transcription (`~14–16 s` CPU / `~2–4 s` Modal T4 GPU):** Run Faster-Whisper on Chunk `0` immediately.
3. **Step C — Early Top-3 Moment Selection + Segment-Direct Subtitles (`< 1 s`):** Run `IncrementalMomentDetector` on Chunk `0`, select the top `3` non-overlapping candidates from `0–300 s`, and pass Chunk `0`'s timestamped segments directly to subtitle generation (no wait for full-video SQLite `save_transcript`).
4. **Step D — Priority Bounded Render (`~5–7 s` for 3 clips at `concurrency=2–3`):** Dispatch those 3 clips immediately to `BatchRenderingService` and publish them as `ready` in the Studio UI.
5. **Step E — Progressive Background Continuation:** While the user previews/downloads the first 3 clips, Chunks `1..N` finish transcription, run `IncrementalMomentDetector`, merge into global ranking (`RANKING_CANDIDATES`), and stream clips `4..10/30/50/100` progressively into the same Studio job.

---

## 7. Local vs. Cloud Performance Feasibility

> **Measured** = Observed in Phase 8.2G `benchmark_82g.py` on `Intel i5 13th Gen`, `16 GB RAM`, `balanced` (`base` CPU `int8`, `conc=2`, `veryfast`).  
> **Estimate** = Linear/parallel projection from measured per-minute rates (`aud ~0.068 s/min`, `trans ~3.33 s/min`, `render ~1.5–3.3 s/clip`).

### 7A. Current Phase 8.2F Pipeline (Wait-for-All-Chunks Before Rendering)

| Video Length | Audio + Chunking | Transcription (`base` `int8`) | Detection + Selection | First 3 Clips Ready (Current) | All 10 / 100 Clips Total | Meets `<=120 s` First-3 Target? |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **10 min** (10 clips) | `0.63 s` *(Measured)* | `26.83 s` *(Measured)* | `0.02 s` *(Measured)* | **`34.93 s`** *(Measured)* | `52.31 s` (10 clips) *(Measured)* | **Yes** (Measured) |
| **30 min** (10 clips) | `2.06 s` *(Measured)* | `99.82 s` *(Measured)* | `0.14 s` *(Measured)* | **`111.89 s`** *(Measured)* | `135.19 s` (10 clips) *(Measured)* | **Borderline** (Measured) |
| **60 min** (50 clips) | `~4.1 s` *(Estimate)* | `~199.6 s` *(Estimate)* | `~0.4 s` *(Estimate)* | **`~214 s`** *(Estimate)* | `~365 s` (50 clips) *(Estimate)* | **No** |
| **120 min** (100 clips) | `~8.2 s` *(Estimate)* | `~399.3 s` *(Estimate)* | `~1.0 s` *(Estimate)* | **`~418 s`** *(Estimate)* | `~741 s` (100 clips) *(Estimate)* | **No** |

### 7B. With Chunk-0 Early Delivery (Local CPU vs. Modal T4 GPU Estimate)

| Video Length | Local CPU (`Chunk-0 Early` Estimate) | Modal `T4` GPU (`Chunk-0 Early` Estimate, incl. `~10 s` warm container/IO) | Meets `<=120 s` First-3 Target? |
| :--- | :--- | :--- | :--- |
| **10 min** | `~20–24 s` | `~15–20 s` | **Yes** (both) |
| **30 min** | `~22–26 s` | `~16–22 s` | **Yes** (both) |
| **60 min** | `~24–30 s` | `~18–25 s` | **Yes** (both) |
| **120 min** | `~26–35 s` | `~20–28 s` | **Yes** (both, *excluding initial user upload time to R2*) |

*Important engineering caveat:* Both Chunk-0 estimates assume source media is already in local/R2 processing storage and that the first `5 minutes` of the video contain at least `3` valid speech/highlight candidates. Total background completion for all `100` clips on a `120-min` video remains `~12.4 min` locally vs. `~1.5–2.5 min` with parallel Modal GPU + `8–12` cloud FFmpeg workers.

---

## 8. Estimated Costs & Unexpected Charge Risks Beyond Free Tier

| Resource | Free-Tier Ceiling | Estimated Usage per 2-Hr Video (`100` clips) | Unit Cost Beyond Free Tier (Published) | Unexpected Charge Risk & Mitigation |
| :--- | :--- | :--- | :--- | :--- |
| **Cloudflare R2 Storage** | `10 GB-mo` | `~2.0 GB` source + `~1.5 GB` clips = `~3.5 GB` | `$0.015 / GB-mo` | **Low risk.** Enforce `24h–72h` object lifecycle auto-delete so concurrent jobs stay `<10 GB`. |
| **Cloudflare R2 Egress** | Unlimited (`$0`) | `~1.5 GB` clip downloads | `$0.00 / GB` | **Zero egress risk.** |
| **Modal GPU (`T4` / `L4`)** | `$30/mo` credit | `~0.10–0.20` GPU-hrs (~`$0.06–$0.16` per 2-hr video) | `~$0.59/hr` (`T4`) / `~$0.80/hr` (`L4`) | **Medium risk** if runaway loops occur. Set Modal workspace **hard spend limit = `$30/mo`** (alerts + cutoff). |
| **Neon Postgres** | `1 GB`, `100 CU-hrs/mo` | `<5 MB` metadata, `~0.5 CU-hr` | Pay-as-you-go if upgraded | **Zero risk** on Free plan (hard quota pause rather than surprise bill unless upgraded). |
| **Upstash Redis** | `250 MB`, `500K cmd/mo` | `~2,000–5,000` commands | `$0.20 / 100K` commands (if upgraded) | **Zero risk** on Free plan (no card required; requests rejected at limit). |
| **AWS / GCP** | `1–5 GB` egress | `~1.5 GB`+ | `$0.09–$0.12 / GB` egress | **High risk** on video apps (no automatic hard billing cutoff). **Avoid for media serving.** |

---

## 9. Security & Reliability Considerations

1. **Direct-to-Storage Presigned Uploads (R2):** Generate short-lived (`15 min`) presigned `PUT` URLs with strict `Content-Length` bounds and MIME checks; never proxy 2 GB uploads through a `512 MB` Render Free API container.
2. **Media Validation & FFmpeg Hardening:** Validate uploaded files with `ffprobe` (duration `<= 7,200 s`, valid video/audio streams, reject malformed/polyglot containers or external playlist SSRF in `ffmpeg`/`yt-dlp`).
3. **Temp Disk Cleanup:** Every worker must wrap job execution in `try/finally` cleanup of temp WAVs, chunks, and intermediate MP4s, plus a periodic reaper for orphaned directories older than `2 hours`.
4. **Retries, Idempotency & Dead-Letter Handling:** Make chunk transcription and individual clip rendering idempotent (`(job_id, chunk_index)` and `(job_id, clip_index)` keys). Individual clip render failures must mark that clip failed without failing the whole job (`PARTIALLY_COMPLETED` already supported in Phase 8.2F).
5. **Process Isolation & Secrets:** Run `yt-dlp` and `ffmpeg` in unprivileged worker containers with no access to database admin credentials or R2 root keys (workers only receive scoped object keys/presigned URLs).

---

## 10. Risks & Unresolved Questions

1. **Chunk-0 Quality vs. Global Ranking:** Delivering the first 3 clips from `0–300 s` trades global optimality for speed. If a 2-hour podcast has a `5-minute` silent intro or sponsor read, Chunk 0 may yield weak clips; a fallback should immediately scan Chunk `1` (`300–600 s`) before locking the first 3 clips.
2. **Subtitle Generation Refactor Needed:** `generate_subtitles_for_clip()` currently reads the full-video transcript from SQLite; it must be refactored to accept chunk-level segments directly (planned for implementation phase, not done here).
3. **YouTube Ingestion (`yt-dlp`) in Cloud IPs:** Datacenter IPs (Render, Modal, GCP, AWS) frequently hit YouTube bot-detection/rate-limits compared to residential local IPs. Direct file upload to R2 is reliable; cloud `yt-dlp` may require fallback handling or local/residential fetch.
4. **Modal Card-on-File Requirement:** Although Modal Starter gives `$30/mo` free credits, it requires a payment method on file. If strict "no card entered anywhere" is required, the ₹0 deployment is limited to **Local CPU worker + R2 + Neon + Upstash**.

---

## 11. Recommended Next Implementation Phase

**Recommended Phase 9A — Chunk-0 Early Delivery & Storage Abstraction (Zero-Cost Local Validation):**
1. **Refactor `clipping_orchestrator.py` + `subtitle_service.py`** so Chunk `0` (`0–300 s`) audio extraction, transcription, moment detection, segment-direct subtitle generation, and priority 3-clip rendering execute immediately in parallel before Chunks `1..N` finish.
2. **Add an S3-compatible `StorageBackend` interface** (`LocalStorageBackend` default + `R2StorageBackend` via `boto3`/presigned URLs) without migrating SQLite or changing the frontend Studio UI yet.
3. **Benchmark a real 60-min and 120-min video locally** with Chunk-0 Early Delivery to verify whether `time_to_first_3_clips <= 120 s` is achieved on local CPU before introducing any cloud worker deployment.
