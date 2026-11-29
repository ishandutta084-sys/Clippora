import sqlite3
import uuid
from contextlib import contextmanager
from typing import Optional, Dict, Any, Generator, List, Tuple
from app.core.config import settings


@contextmanager
def get_db_connection() -> Generator[sqlite3.Connection, None, None]:
    """Provide a transactional SQLite database connection with row-mapping."""
    conn = sqlite3.connect(settings.db_path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        # Enable WAL mode for better concurrency and enforce foreign key constraints
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize or migrate SQLite database schema, preserving existing records."""
    # Ensure parent storage directory exists
    settings.init_storage()

    with get_db_connection() as conn:
        cursor = conn.cursor()

        # 1. Ensure baseline videos table exists
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS videos (
                id TEXT PRIMARY KEY,
                original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                mime_type TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'UPLOADED',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        # 2. Inspect existing columns for safe, non-destructive migration
        cursor.execute("PRAGMA table_info(videos);")
        existing_columns = {row["name"] for row in cursor.fetchall()}

        # 3. Define schema columns to add if missing
        columns_to_migrate = [
            ("duration_seconds", "REAL"),
            ("width", "INTEGER"),
            ("height", "INTEGER"),
            ("frame_rate", "REAL"),
            ("video_codec", "TEXT"),
            ("pixel_format", "TEXT"),
            ("bitrate", "INTEGER"),
            ("audio_codec", "TEXT"),
            ("audio_sample_rate", "INTEGER"),
            ("audio_channels", "INTEGER"),
            ("format_name", "TEXT"),
            ("metadata_status", "TEXT DEFAULT 'PENDING'"),
            ("metadata_error", "TEXT"),
            ("thumbnail_filename", "TEXT"),
            ("thumbnail_status", "TEXT DEFAULT 'PENDING'"),
            ("thumbnail_error", "TEXT"),
        ]

        for col_name, col_type in columns_to_migrate:
            if col_name not in existing_columns:
                cursor.execute(f"ALTER TABLE videos ADD COLUMN {col_name} {col_type};")

        # 4. Create useful indexes for lookups, search and filtering
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_videos_created_at ON videos(created_at);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_videos_status ON videos(status);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_videos_metadata_status ON videos(metadata_status);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_videos_thumbnail_status ON videos(thumbnail_status);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_videos_original_filename ON videos(original_filename);"
        )

        # 5. Ensure Phase 3 transcripts and transcript_segments tables exist (idempotent)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS transcripts (
                id TEXT PRIMARY KEY,
                video_id TEXT NOT NULL UNIQUE REFERENCES videos(id) ON DELETE CASCADE,
                language TEXT,
                language_probability REAL,
                audio_duration REAL NOT NULL DEFAULT 0.0,
                processing_duration REAL NOT NULL DEFAULT 0.0,
                full_text TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'COMPLETED',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS transcript_segments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                transcript_id TEXT NOT NULL REFERENCES transcripts(id) ON DELETE CASCADE,
                segment_index INTEGER NOT NULL,
                start_time REAL NOT NULL CHECK (start_time >= 0.0),
                end_time REAL NOT NULL CHECK (end_time > start_time),
                text TEXT NOT NULL,
                avg_log_probability REAL,
                no_speech_probability REAL,
                UNIQUE (transcript_id, segment_index)
            );
            """
        )

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_transcripts_video_id ON transcripts(video_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_transcripts_status ON transcripts(status);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_transcript_segments_transcript_id ON transcript_segments(transcript_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_transcript_segments_order ON transcript_segments(transcript_id, segment_index);"
        )

        # 6. Ensure Phase 3 transcription_jobs table exists (idempotent)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS transcription_jobs (
                id TEXT PRIMARY KEY,
                video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                status TEXT NOT NULL DEFAULT 'queued'
                    CHECK (status IN ('queued', 'processing', 'completed', 'failed', 'cancelled')),
                progress INTEGER NOT NULL DEFAULT 0
                    CHECK (progress >= 0 AND progress <= 100),
                current_stage TEXT NOT NULL DEFAULT 'queued',
                language_requested TEXT,
                error_message TEXT,
                transcript_id TEXT REFERENCES transcripts(id) ON DELETE SET NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_transcription_jobs_video_id ON transcription_jobs(video_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_transcription_jobs_status ON transcription_jobs(status);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_transcription_jobs_created_at ON transcription_jobs(created_at);"
        )
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_transcription_jobs_active_video
            ON transcription_jobs(video_id)
            WHERE status IN ('queued', 'processing');
            """
        )

        # 7. Ensure Phase 5 clips table exists (idempotent)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS clips (
                id TEXT PRIMARY KEY,
                video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                candidate_id TEXT NOT NULL,
                start_time REAL NOT NULL CHECK (start_time >= 0.0),
                end_time REAL NOT NULL CHECK (end_time > start_time),
                requested_duration REAL NOT NULL CHECK (requested_duration > 0.0),
                actual_duration REAL,
                stored_filename TEXT,
                file_size INTEGER,
                status TEXT NOT NULL DEFAULT 'PENDING'
                    CHECK (status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')),
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clips_video_id ON clips(video_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clips_candidate_id ON clips(candidate_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clips_status ON clips(status);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clips_created_at ON clips(created_at);"
        )

        # 8. Ensure Phase 5 clip_variants table exists and supports smart_crop (idempotent)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS clip_variants (
                id TEXT PRIMARY KEY,
                source_clip_id TEXT NOT NULL REFERENCES clips(id) ON DELETE CASCADE,
                video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                conversion_mode TEXT NOT NULL CHECK (conversion_mode IN ('fit', 'center_crop', 'smart_crop')),
                requested_mode TEXT,
                actual_mode TEXT,
                detection_method TEXT,
                sampled_frames INTEGER,
                successful_detections INTEGER,
                fallback_occurred INTEGER NOT NULL DEFAULT 0,
                fallback_reason TEXT,
                tracking_metadata TEXT,
                output_filename TEXT,
                width INTEGER NOT NULL CHECK (width > 0),
                height INTEGER NOT NULL CHECK (height > 0),
                file_size INTEGER,
                duration_seconds REAL,
                status TEXT NOT NULL DEFAULT 'PENDING'
                    CHECK (status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')),
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )

        # Safe non-destructive migration for existing Task 5.3 clip_variants tables
        cursor.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='clip_variants';"
        )
        cv_row = cursor.fetchone()
        if cv_row and "'smart_crop'" not in (cv_row["sql"] or ""):
            cursor.execute(
                """
                CREATE TABLE clip_variants_new (
                    id TEXT PRIMARY KEY,
                    source_clip_id TEXT NOT NULL REFERENCES clips(id) ON DELETE CASCADE,
                    video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                    conversion_mode TEXT NOT NULL CHECK (conversion_mode IN ('fit', 'center_crop', 'smart_crop')),
                    requested_mode TEXT,
                    actual_mode TEXT,
                    detection_method TEXT,
                    sampled_frames INTEGER,
                    successful_detections INTEGER,
                    fallback_occurred INTEGER NOT NULL DEFAULT 0,
                    fallback_reason TEXT,
                    tracking_metadata TEXT,
                    output_filename TEXT,
                    width INTEGER NOT NULL CHECK (width > 0),
                    height INTEGER NOT NULL CHECK (height > 0),
                    file_size INTEGER,
                    duration_seconds REAL,
                    status TEXT NOT NULL DEFAULT 'PENDING'
                        CHECK (status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')),
                    error_message TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            cursor.execute(
                """
                INSERT INTO clip_variants_new (
                    id, source_clip_id, video_id, conversion_mode,
                    requested_mode, actual_mode, output_filename,
                    width, height, file_size, duration_seconds,
                    status, error_message, created_at, updated_at
                )
                SELECT
                    id, source_clip_id, video_id, conversion_mode,
                    conversion_mode, conversion_mode, output_filename,
                    width, height, file_size, duration_seconds,
                    status, error_message, created_at, updated_at
                FROM clip_variants;
                """
            )
            cursor.execute("DROP TABLE clip_variants;")
            cursor.execute("ALTER TABLE clip_variants_new RENAME TO clip_variants;")

        cursor.execute("PRAGMA table_info(clip_variants);")
        existing_cv_cols = {row["name"] for row in cursor.fetchall()}
        cv_migrations = [
            ("requested_mode", "TEXT"),
            ("actual_mode", "TEXT"),
            ("detection_method", "TEXT"),
            ("sampled_frames", "INTEGER"),
            ("successful_detections", "INTEGER"),
            ("fallback_occurred", "INTEGER NOT NULL DEFAULT 0"),
            ("fallback_reason", "TEXT"),
            ("tracking_metadata", "TEXT"),
        ]
        for col_name, col_type in cv_migrations:
            if col_name not in existing_cv_cols:
                cursor.execute(f"ALTER TABLE clip_variants ADD COLUMN {col_name} {col_type};")

        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clip_variants_source_clip_id ON clip_variants(source_clip_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clip_variants_video_id ON clip_variants(video_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clip_variants_status ON clip_variants(status);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clip_variants_created_at ON clip_variants(created_at);"
        )

        # 9. Ensure Phase 5 subtitles table exists (idempotent)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS subtitles (
                id TEXT PRIMARY KEY,
                clip_id TEXT NOT NULL REFERENCES clips(id) ON DELETE CASCADE,
                transcript_id TEXT REFERENCES transcripts(id) ON DELETE SET NULL,
                subtitle_format TEXT NOT NULL CHECK (subtitle_format IN ('srt', 'vtt')),
                stored_filename TEXT,
                cue_count INTEGER NOT NULL DEFAULT 0,
                file_size INTEGER,
                status TEXT NOT NULL DEFAULT 'PENDING'
                    CHECK (status IN ('PENDING', 'COMPLETED', 'FAILED')),
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_subtitles_clip_id ON subtitles(clip_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_subtitles_transcript_id ON subtitles(transcript_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_subtitles_status ON subtitles(status);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_subtitles_created_at ON subtitles(created_at);"
        )

        # 10. Ensure Phase 5 burned_clips table exists (idempotent)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS burned_clips (
                id TEXT PRIMARY KEY,
                source_clip_id TEXT NOT NULL REFERENCES clips(id) ON DELETE CASCADE,
                source_variant_id TEXT REFERENCES clip_variants(id) ON DELETE SET NULL,
                subtitle_id TEXT NOT NULL REFERENCES subtitles(id) ON DELETE CASCADE,
                video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                style_preset TEXT NOT NULL CHECK (style_preset IN ('classic', 'bold_shorts', 'minimal', 'custom')),
                style_config TEXT,
                output_filename TEXT,
                width INTEGER,
                height INTEGER,
                file_size INTEGER,
                duration_seconds REAL,
                status TEXT NOT NULL DEFAULT 'PENDING'
                    CHECK (status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')),
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_burned_clips_source_clip_id ON burned_clips(source_clip_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_burned_clips_subtitle_id ON burned_clips(subtitle_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_burned_clips_status ON burned_clips(status);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_burned_clips_created_at ON burned_clips(created_at);"
        )

        # 11. Ensure Phase 5 render_jobs and render_job_items tables exist (idempotent)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS render_jobs (
                id TEXT PRIMARY KEY,
                video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                status TEXT NOT NULL DEFAULT 'queued'
                    CHECK (status IN ('queued', 'processing', 'completed', 'partially_completed', 'failed', 'cancelled')),
                total_clips INTEGER NOT NULL CHECK (total_clips >= 0),
                completed_clips INTEGER NOT NULL DEFAULT 0 CHECK (completed_clips >= 0),
                failed_clips INTEGER NOT NULL DEFAULT 0 CHECK (failed_clips >= 0),
                progress_percentage REAL NOT NULL DEFAULT 0.0
                    CHECK (progress_percentage >= 0.0 AND progress_percentage <= 100.0),
                current_stage TEXT NOT NULL DEFAULT 'queued',
                request_config TEXT NOT NULL,
                export_zip_filename TEXT,
                export_zip_size INTEGER,
                error_summary TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS render_job_items (
                id TEXT PRIMARY KEY,
                job_id TEXT NOT NULL REFERENCES render_jobs(id) ON DELETE CASCADE,
                video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                candidate_id TEXT NOT NULL,
                item_index INTEGER NOT NULL CHECK (item_index >= 0),
                start_time REAL NOT NULL CHECK (start_time >= 0.0),
                end_time REAL NOT NULL CHECK (end_time > start_time),
                status TEXT NOT NULL DEFAULT 'queued'
                    CHECK (status IN ('queued', 'processing', 'completed', 'failed', 'cancelled')),
                current_stage TEXT NOT NULL DEFAULT 'queued',
                extracted_clip_id TEXT REFERENCES clips(id) ON DELETE SET NULL,
                variant_id TEXT REFERENCES clip_variants(id) ON DELETE SET NULL,
                subtitle_id TEXT REFERENCES subtitles(id) ON DELETE SET NULL,
                burned_clip_id TEXT REFERENCES burned_clips(id) ON DELETE SET NULL,
                final_output_filename TEXT,
                final_file_size INTEGER,
                final_duration_seconds REAL,
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (job_id, candidate_id)
            );
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_render_jobs_video_id ON render_jobs(video_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_render_jobs_status ON render_jobs(status);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_render_jobs_created_at ON render_jobs(created_at);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_render_job_items_job_id ON render_job_items(job_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_render_job_items_status ON render_job_items(status);"
        )

        # 12. Ensure Phase 6 clip_contents table exists (idempotent)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS clip_contents (
                id TEXT PRIMARY KEY,
                video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                clip_id TEXT NOT NULL REFERENCES clips(id) ON DELETE CASCADE,
                candidate_id TEXT,
                version_number INTEGER NOT NULL DEFAULT 1 CHECK (version_number >= 1),
                target_platform TEXT NOT NULL
                    CHECK (target_platform IN ('instagram_reels', 'youtube_shorts', 'tiktok')),
                language TEXT NOT NULL DEFAULT 'en',
                generation_method TEXT NOT NULL
                    CHECK (generation_method IN ('deterministic_template', 'local_llm')),
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'completed', 'failed')),
                title TEXT,
                hook TEXT,
                is_hook_spoken INTEGER NOT NULL DEFAULT 0,
                caption TEXT,
                description TEXT,
                hashtags TEXT NOT NULL DEFAULT '[]',
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (clip_id, target_platform, version_number)
            );
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clip_contents_video_id ON clip_contents(video_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clip_contents_clip_id ON clip_contents(clip_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clip_contents_platform ON clip_contents(target_platform);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clip_contents_status ON clip_contents(status);"
        )

        # 13. Ensure Phase 6.5 platform_content_packages table exists (idempotent)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS platform_content_packages (
                id TEXT PRIMARY KEY,
                video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                clip_id TEXT NOT NULL REFERENCES clips(id) ON DELETE CASCADE,
                source_content_id TEXT NOT NULL REFERENCES clip_contents(id) ON DELETE CASCADE,
                source_content_version INTEGER NOT NULL CHECK (source_content_version >= 1),
                target_platform TEXT NOT NULL
                    CHECK (target_platform IN ('instagram_reels', 'youtube_shorts', 'tiktok')),
                package_version INTEGER NOT NULL DEFAULT 1 CHECK (package_version >= 1),
                selected_title TEXT,
                selected_hook TEXT,
                hook_type TEXT,
                formatted_caption TEXT,
                formatted_description TEXT,
                hashtags TEXT NOT NULL DEFAULT '[]',
                combined_text TEXT NOT NULL,
                validation_status TEXT NOT NULL DEFAULT 'valid'
                    CHECK (validation_status IN ('valid', 'invalid')),
                validation_warnings TEXT NOT NULL DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (clip_id, target_platform, package_version)
            );
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_platform_packages_clip_id ON platform_content_packages(clip_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_platform_packages_source_id ON platform_content_packages(source_content_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_platform_packages_platform ON platform_content_packages(target_platform);"
        )

        # 14. Ensure Unified Clipping Jobs table exists (idempotent)
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS clipping_jobs (
                id TEXT PRIMARY KEY,
                video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                render_job_id TEXT REFERENCES render_jobs(id) ON DELETE SET NULL,
                requested_clip_count INTEGER NOT NULL CHECK (requested_clip_count IN (10, 30, 50, 100)),
                found_clip_count INTEGER,
                status TEXT NOT NULL DEFAULT 'queued'
                    CHECK (status IN ('queued', 'processing', 'completed', 'partially_completed', 'failed', 'cancelled')),
                current_stage TEXT NOT NULL DEFAULT 'queued',
                progress_percentage REAL NOT NULL DEFAULT 0.0
                    CHECK (progress_percentage >= 0.0 AND progress_percentage <= 100.0),
                status_message TEXT,
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                started_at TIMESTAMP,
                completed_at TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clipping_jobs_video_id ON clipping_jobs(video_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_clipping_jobs_status ON clipping_jobs(status);"
        )
        cursor.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_clipping_jobs_active_video
            ON clipping_jobs(video_id)
            WHERE status IN ('queued', 'processing');
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS youtube_ingestion_jobs (
                id TEXT PRIMARY KEY,
                canonical_url TEXT NOT NULL UNIQUE,
                video_id TEXT NOT NULL,
                requested_clip_count INTEGER
                    CHECK (requested_clip_count IS NULL OR requested_clip_count IN (10, 30, 50, 100)),
                auto_start_clipping INTEGER NOT NULL DEFAULT 0
                    CHECK (auto_start_clipping IN (0, 1)),
                status TEXT NOT NULL DEFAULT 'queued'
                    CHECK (status IN ('queued', 'downloading', 'ingested', 'failed', 'cancelled')),
                downloaded_bytes INTEGER,
                total_bytes INTEGER,
                status_message TEXT,
                error_message TEXT,
                clipping_job_id TEXT REFERENCES clipping_jobs(id) ON DELETE SET NULL,
                cancel_requested INTEGER NOT NULL DEFAULT 0
                    CHECK (cancel_requested IN (0, 1)),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP
            );
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_youtube_ingestion_jobs_status ON youtube_ingestion_jobs(status);"
        )

        # Safe idempotent migration for Phase 8.2B chunked transcription progress
        for tbl in ("transcription_jobs", "clipping_jobs"):
            cursor.execute(f"PRAGMA table_info({tbl});")
            cols = {row["name"] for row in cursor.fetchall()}
            if "chunk_progress_json" not in cols:
                cursor.execute(f"ALTER TABLE {tbl} ADD COLUMN chunk_progress_json TEXT;")
            if tbl == "clipping_jobs" and "incremental_progress_json" not in cols:
                cursor.execute("ALTER TABLE clipping_jobs ADD COLUMN incremental_progress_json TEXT;")

        # Safe idempotent migration to allow 'cancelled' status in legacy clipping_jobs tables
        cursor.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='clipping_jobs';")
        cj_ddl_row = cursor.fetchone()
        if cj_ddl_row and cj_ddl_row["sql"] and "'cancelled'" not in cj_ddl_row["sql"]:
            cursor.execute("PRAGMA foreign_keys = OFF;")
            cursor.execute(
                """
                CREATE TABLE clipping_jobs_new (
                    id TEXT PRIMARY KEY,
                    video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
                    render_job_id TEXT REFERENCES render_jobs(id) ON DELETE SET NULL,
                    requested_clip_count INTEGER NOT NULL CHECK (requested_clip_count IN (10, 30, 50, 100)),
                    found_clip_count INTEGER,
                    status TEXT NOT NULL DEFAULT 'queued'
                        CHECK (status IN ('queued', 'processing', 'completed', 'partially_completed', 'failed', 'cancelled')),
                    current_stage TEXT NOT NULL DEFAULT 'queued',
                    progress_percentage REAL NOT NULL DEFAULT 0.0
                        CHECK (progress_percentage >= 0.0 AND progress_percentage <= 100.0),
                    status_message TEXT,
                    error_message TEXT,
                    chunk_progress_json TEXT,
                    incremental_progress_json TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    started_at TIMESTAMP,
                    completed_at TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            cursor.execute(
                """
                INSERT INTO clipping_jobs_new (
                    id, video_id, render_job_id, requested_clip_count, found_clip_count,
                    status, current_stage, progress_percentage, status_message, error_message,
                    chunk_progress_json, incremental_progress_json,
                    created_at, started_at, completed_at, updated_at
                )
                SELECT
                    id, video_id, render_job_id, requested_clip_count, found_clip_count,
                    status, current_stage, progress_percentage, status_message, error_message,
                    chunk_progress_json, incremental_progress_json,
                    created_at, started_at, completed_at, updated_at
                FROM clipping_jobs;
                """
            )
            cursor.execute("DROP TABLE clipping_jobs;")
            cursor.execute("ALTER TABLE clipping_jobs_new RENAME TO clipping_jobs;")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_clipping_jobs_video_id ON clipping_jobs(video_id);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_clipping_jobs_status ON clipping_jobs(status);")
            cursor.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_clipping_jobs_active_video
                ON clipping_jobs(video_id)
                WHERE status IN ('queued', 'processing');
                """
            )
            cursor.execute("PRAGMA foreign_keys = ON;")

        # Safe idempotent migration for Phase 6.2 title & hook variation metadata
        cursor.execute("PRAGMA table_info(clip_contents);")
        existing_cc_cols = {row["name"] for row in cursor.fetchall()}
        cc_migrations = [
            ("title_style", "TEXT"),
            ("title_variations", "TEXT NOT NULL DEFAULT '[]'"),
            ("hook_type", "TEXT"),
            ("hook_source_start", "REAL"),
            ("hook_source_end", "REAL"),
            ("hook_variations", "TEXT NOT NULL DEFAULT '[]'"),
            ("caption_style", "TEXT"),
            ("caption_variations", "TEXT NOT NULL DEFAULT '[]'"),
            ("description_style", "TEXT"),
            ("description_variations", "TEXT NOT NULL DEFAULT '[]'"),
            ("hashtag_items", "TEXT NOT NULL DEFAULT '[]'"),
        ]
        for col_name, col_type in cc_migrations:
            if col_name not in existing_cc_cols:
                cursor.execute(f"ALTER TABLE clip_contents ADD COLUMN {col_name} {col_type};")


def insert_video(
    video_id: str,
    original_filename: str,
    stored_filename: str,
    file_size: int,
    mime_type: str,
    status: str = "UPLOADED",
    metadata_status: str = "PENDING",
    thumbnail_status: str = "PENDING",
) -> Dict[str, Any]:
    """Insert a new video record into SQLite using parameterized queries."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO videos (
                id, original_filename, stored_filename, file_size, mime_type,
                status, metadata_status, thumbnail_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                video_id,
                original_filename,
                stored_filename,
                file_size,
                mime_type,
                status,
                metadata_status,
                thumbnail_status,
            ),
        )
        cursor.execute("SELECT * FROM videos WHERE id = ?;", (video_id,))
        row = cursor.fetchone()
        return dict(row) if row else {}


def update_video_source_file(
    *,
    video_id: str,
    original_filename: str,
    stored_filename: str,
    file_size: int,
    mime_type: str,
) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE videos SET
                original_filename = ?,
                stored_filename = ?,
                file_size = ?,
                mime_type = ?,
                status = 'UPLOADED',
                metadata_status = 'PENDING',
                metadata_error = NULL,
                thumbnail_status = 'PENDING',
                thumbnail_filename = NULL,
                thumbnail_error = NULL
            WHERE id = ?;
            """,
            (original_filename, stored_filename, file_size, mime_type, video_id),
        )
        cursor.execute("SELECT * FROM videos WHERE id = ?;", (video_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_video_metadata(
    video_id: str,
    metadata_status: str,
    metadata: Optional[Dict[str, Any]] = None,
    error: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update technical video metadata fields and metadata extraction status."""
    meta = metadata or {}
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE videos SET
                metadata_status = ?,
                metadata_error = ?,
                duration_seconds = ?,
                width = ?,
                height = ?,
                frame_rate = ?,
                video_codec = ?,
                pixel_format = ?,
                bitrate = ?,
                audio_codec = ?,
                audio_sample_rate = ?,
                audio_channels = ?,
                format_name = ?
            WHERE id = ?;
            """,
            (
                metadata_status,
                error,
                meta.get("duration_seconds"),
                meta.get("width"),
                meta.get("height"),
                meta.get("frame_rate"),
                meta.get("video_codec"),
                meta.get("pixel_format"),
                meta.get("bitrate"),
                meta.get("audio_codec"),
                meta.get("audio_sample_rate"),
                meta.get("audio_channels"),
                meta.get("format_name"),
                video_id,
            ),
        )
        cursor.execute("SELECT * FROM videos WHERE id = ?;", (video_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_video_thumbnail(
    video_id: str,
    thumbnail_status: str,
    thumbnail_filename: Optional[str] = None,
    error: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update video thumbnail filename, status, and error description."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE videos SET
                thumbnail_status = ?,
                thumbnail_filename = ?,
                thumbnail_error = ?
            WHERE id = ?;
            """,
            (thumbnail_status, thumbnail_filename, error, video_id),
        )
        cursor.execute("SELECT * FROM videos WHERE id = ?;", (video_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_video_by_id(video_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve video record metadata by video ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM videos WHERE id = ?;", (video_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def list_videos(
    page: int = 1,
    limit: int = 20,
    search: Optional[str] = None,
    status: Optional[str] = None,
    metadata_status: Optional[str] = None,
    thumbnail_status: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    """
    Retrieve paginated, searched, and filtered video records using parameterized queries.
    Returns (items, total_count).
    """
    conditions = []
    params: List[Any] = []

    if search:
        # Escape SQL LIKE wildcards ('%', '_', and '\')
        escaped_search = (
            search.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        conditions.append("original_filename LIKE ? ESCAPE '\\'")
        params.append(f"%{escaped_search}%")

    if status:
        conditions.append("status = ?")
        params.append(status)

    if metadata_status:
        conditions.append("metadata_status = ?")
        params.append(metadata_status)

    if thumbnail_status:
        conditions.append("thumbnail_status = ?")
        params.append(thumbnail_status)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    offset = (max(1, page) - 1) * limit

    with get_db_connection() as conn:
        cursor = conn.cursor()

        # 1. Total matching count
        count_query = f"SELECT COUNT(*) FROM videos {where_clause};"
        cursor.execute(count_query, params)
        total_count = cursor.fetchone()[0]

        # 2. Paginated rows ordered newest-first with secondary deterministic id ordering
        items_query = f"""
            SELECT * FROM videos
            {where_clause}
            ORDER BY created_at DESC, id DESC
            LIMIT ? OFFSET ?;
        """
        cursor.execute(items_query, params + [limit, offset])
        items = [dict(row) for row in cursor.fetchall()]

        return items, total_count


def delete_video_by_id(video_id: str) -> bool:
    """Delete video record by ID. Returns True if a record was removed."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM videos WHERE id = ?;", (video_id,))
        return cursor.rowcount > 0


def get_storage_db_stats() -> Dict[str, Any]:
    """Retrieve aggregate database storage counts and total file size."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT COUNT(*) AS total_count, COALESCE(SUM(file_size), 0) AS total_bytes
            FROM videos;
            """
        )
        row = cursor.fetchone()
        return dict(row) if row else {"total_count": 0, "total_bytes": 0}


def save_transcript(
    video_id: str,
    formatted_transcript: Any,
    status: str = "COMPLETED",
    transcript_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Save or atomically replace the current transcript and its segments for a video.
    Rolls back the entire transaction if any step fails.
    """
    payload = (
        formatted_transcript.to_dict()
        if hasattr(formatted_transcript, "to_dict")
        else dict(formatted_transcript)
    )
    segments = payload.get("segments", [])

    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Verify target video exists
        cursor.execute("SELECT id FROM videos WHERE id = ?;", (video_id,))
        if cursor.fetchone() is None:
            raise LookupError(f"Video '{video_id}' does not exist.")

        # Check if a transcript already exists for this video (re-transcription case)
        cursor.execute("SELECT id FROM transcripts WHERE video_id = ?;", (video_id,))
        existing = cursor.fetchone()

        if existing is not None:
            active_transcript_id = existing["id"]
            cursor.execute(
                """
                UPDATE transcripts SET
                    language = ?,
                    language_probability = ?,
                    audio_duration = ?,
                    processing_duration = ?,
                    full_text = ?,
                    status = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?;
                """,
                (
                    payload.get("language"),
                    payload.get("language_probability"),
                    payload.get("audio_duration", 0.0),
                    payload.get("processing_duration", 0.0),
                    payload.get("full_text", ""),
                    status,
                    active_transcript_id,
                ),
            )
            cursor.execute(
                "DELETE FROM transcript_segments WHERE transcript_id = ?;",
                (active_transcript_id,),
            )
        else:
            active_transcript_id = transcript_id or str(uuid.uuid4())
            cursor.execute(
                """
                INSERT INTO transcripts (
                    id, video_id, language, language_probability,
                    audio_duration, processing_duration, full_text, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    active_transcript_id,
                    video_id,
                    payload.get("language"),
                    payload.get("language_probability"),
                    payload.get("audio_duration", 0.0),
                    payload.get("processing_duration", 0.0),
                    payload.get("full_text", ""),
                    status,
                ),
            )

        if segments:
            segment_rows = [
                (
                    active_transcript_id,
                    seg["segment_index"],
                    seg["start_time"],
                    seg["end_time"],
                    seg["text"],
                    seg.get("avg_log_probability"),
                    seg.get("no_speech_probability"),
                )
                for seg in segments
            ]
            cursor.executemany(
                """
                INSERT INTO transcript_segments (
                    transcript_id, segment_index, start_time, end_time,
                    text, avg_log_probability, no_speech_probability
                )
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                segment_rows,
            )

        cursor.execute("SELECT * FROM transcripts WHERE id = ?;", (active_transcript_id,))
        row = cursor.fetchone()
        return dict(row) if row else {}


def get_transcript_by_video_id(video_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve transcript metadata record for a given video ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM transcripts WHERE video_id = ?;", (video_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_transcript_segments(transcript_id: str) -> List[Dict[str, Any]]:
    """Retrieve transcript segments ordered chronologically by segment_index."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM transcript_segments
            WHERE transcript_id = ?
            ORDER BY segment_index ASC;
            """,
            (transcript_id,),
        )
        return [dict(row) for row in cursor.fetchall()]


def get_transcript_with_segments(video_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve transcript metadata along with its ordered segments for a video ID."""
    transcript = get_transcript_by_video_id(video_id)
    if transcript is None:
        return None
    transcript["segments"] = get_transcript_segments(transcript["id"])
    return transcript


def delete_transcript_by_video_id(video_id: str) -> bool:
    """Delete transcript (and cascade segments) for a video ID. Returns True if deleted."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM transcripts WHERE video_id = ?;", (video_id,))
        return cursor.rowcount > 0


# =========================================================================
# TRANSCRIPTION JOB OPERATIONS (Phase 3, Task 3.6)
# =========================================================================


def get_transcription_job(job_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a transcription job record by job ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM transcription_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_active_transcription_job_for_video(video_id: str) -> Optional[Dict[str, Any]]:
    """Return the active ('queued' or 'processing') job for a video, if any."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM transcription_jobs
            WHERE video_id = ? AND status IN ('queued', 'processing')
            LIMIT 1;
            """,
            (video_id,),
        )
        row = cursor.fetchone()
        return dict(row) if row else None


def count_active_transcription_jobs() -> int:
    """Count total active ('queued' or 'processing') transcription jobs."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM transcription_jobs WHERE status IN ('queued', 'processing');"
        )
        return int(cursor.fetchone()[0])


def create_transcription_job(
    job_id: str,
    video_id: str,
    language_requested: Optional[str] = None,
) -> Tuple[Dict[str, Any], bool]:
    """
    Create a new queued transcription job for a video, or return an existing active job.
    Returns (job_dict, created_new: bool).
    """
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT id FROM videos WHERE id = ?;", (video_id,))
            if cursor.fetchone() is None:
                raise LookupError(f"Video '{video_id}' does not exist.")

            cursor.execute(
                """
                SELECT * FROM transcription_jobs
                WHERE video_id = ? AND status IN ('queued', 'processing')
                LIMIT 1;
                """,
                (video_id,),
            )
            existing = cursor.fetchone()
            if existing is not None:
                return dict(existing), False

            cursor.execute(
                """
                INSERT INTO transcription_jobs (
                    id, video_id, status, progress, current_stage, language_requested
                )
                VALUES (?, ?, 'queued', 0, 'queued', ?);
                """,
                (job_id, video_id, language_requested),
            )
            cursor.execute("SELECT * FROM transcription_jobs WHERE id = ?;", (job_id,))
            row = cursor.fetchone()
            return dict(row), True
    except sqlite3.IntegrityError:
        existing_job = get_active_transcription_job_for_video(video_id)
        if existing_job is not None:
            return existing_job, False
        raise


def update_transcription_job_stage(
    job_id: str,
    *,
    status: str,
    progress: int,
    current_stage: str,
    error_message: Optional[str] = None,
    transcript_id: Optional[str] = None,
    chunk_progress_json: Optional[str] = None,
    incremental_progress_json: Optional[str] = None,
    set_started: bool = False,
    set_completed: bool = False,
) -> Optional[Dict[str, Any]]:
    """Update transcription job status, progress, stage, and optional timestamps."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        started_sql = ", started_at = COALESCE(started_at, CURRENT_TIMESTAMP)" if set_started else ""
        completed_sql = ", completed_at = CURRENT_TIMESTAMP" if set_completed else ""
        cursor.execute(
            f"""
            UPDATE transcription_jobs SET
                status = ?,
                progress = ?,
                current_stage = ?,
                error_message = ?,
                transcript_id = COALESCE(?, transcript_id),
                chunk_progress_json = COALESCE(?, chunk_progress_json),
                updated_at = CURRENT_TIMESTAMP
                {started_sql}
                {completed_sql}
            WHERE id = ?;
            """,
            (
                status,
                progress,
                current_stage,
                error_message,
                transcript_id,
                chunk_progress_json,
                job_id,
            ),
        )
        cursor.execute("SELECT * FROM transcription_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def cancel_queued_transcription_job(job_id: str) -> Optional[Dict[str, Any]]:
    """
    Atomically cancel a job only if it is currently 'queued'.
    Returns updated job dict if cancelled, or None if job was not queued.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE transcription_jobs SET
                status = 'cancelled',
                current_stage = 'cancelled',
                completed_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status = 'queued';
            """,
            (job_id,),
        )
        if cursor.rowcount == 0:
            return None
        cursor.execute("SELECT * FROM transcription_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


# ---------------------------------------------------------------------------
# Phase 5: Rendered Clips Persistence Helpers
# ---------------------------------------------------------------------------

def create_clip_record(
    clip_id: str,
    video_id: str,
    candidate_id: str,
    start_time: float,
    end_time: float,
    requested_duration: float,
    status: str = "PENDING",
) -> Dict[str, Any]:
    """Insert a new clip extraction record into SQLite."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM videos WHERE id = ?;", (video_id,))
        if cursor.fetchone() is None:
            raise LookupError(f"Video '{video_id}' does not exist.")

        cursor.execute(
            """
            INSERT INTO clips (
                id, video_id, candidate_id, start_time, end_time,
                requested_duration, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (
                clip_id,
                video_id,
                candidate_id,
                start_time,
                end_time,
                requested_duration,
                status,
            ),
        )
        cursor.execute("SELECT * FROM clips WHERE id = ?;", (clip_id,))
        row = cursor.fetchone()
        return dict(row) if row else {}


def update_clip_record(
    clip_id: str,
    *,
    status: str,
    actual_duration: Optional[float] = None,
    stored_filename: Optional[str] = None,
    file_size: Optional[int] = None,
    error_message: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update a clip extraction record's status, output metadata, or error message."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE clips SET
                status = ?,
                actual_duration = COALESCE(?, actual_duration),
                stored_filename = COALESCE(?, stored_filename),
                file_size = COALESCE(?, file_size),
                error_message = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (
                status,
                actual_duration,
                stored_filename,
                file_size,
                error_message,
                clip_id,
            ),
        )
        cursor.execute("SELECT * FROM clips WHERE id = ?;", (clip_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_clip_by_id(clip_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a clip record by its unique clip ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM clips WHERE id = ?;", (clip_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def list_clips_by_video_id(video_id: str) -> List[Dict[str, Any]]:
    """Retrieve all clip records associated with a source video ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM clips
            WHERE video_id = ?
            ORDER BY start_time ASC, created_at ASC;
            """,
            (video_id,),
        )
        return [dict(row) for row in cursor.fetchall()]


def delete_clip_by_id(clip_id: str) -> bool:
    """Delete a clip record by its unique ID. Returns True if deleted."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM clips WHERE id = ?;", (clip_id,))
        return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Phase 5: Vertical Clip Variants Persistence Helpers
# ---------------------------------------------------------------------------

def create_clip_variant_record(
    variant_id: str,
    source_clip_id: str,
    video_id: str,
    conversion_mode: str,
    width: int,
    height: int,
    status: str = "PENDING",
    requested_mode: Optional[str] = None,
    actual_mode: Optional[str] = None,
    detection_method: Optional[str] = None,
    sampled_frames: Optional[int] = None,
    successful_detections: Optional[int] = None,
    fallback_occurred: bool = False,
    fallback_reason: Optional[str] = None,
    tracking_metadata: Optional[str] = None,
) -> Dict[str, Any]:
    """Insert a new vertical clip variant record into SQLite."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM clips WHERE id = ?;", (source_clip_id,))
        if cursor.fetchone() is None:
            raise LookupError(f"Source clip '{source_clip_id}' does not exist.")

        cursor.execute(
            """
            INSERT INTO clip_variants (
                id, source_clip_id, video_id, conversion_mode,
                requested_mode, actual_mode, detection_method,
                sampled_frames, successful_detections,
                fallback_occurred, fallback_reason, tracking_metadata,
                width, height, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                variant_id,
                source_clip_id,
                video_id,
                conversion_mode,
                requested_mode or conversion_mode,
                actual_mode or conversion_mode,
                detection_method,
                sampled_frames,
                successful_detections,
                1 if fallback_occurred else 0,
                fallback_reason,
                tracking_metadata,
                width,
                height,
                status,
            ),
        )
        cursor.execute("SELECT * FROM clip_variants WHERE id = ?;", (variant_id,))
        row = cursor.fetchone()
        return dict(row) if row else {}


def update_clip_variant_record(
    variant_id: str,
    *,
    status: str,
    output_filename: Optional[str] = None,
    file_size: Optional[int] = None,
    duration_seconds: Optional[float] = None,
    error_message: Optional[str] = None,
    actual_mode: Optional[str] = None,
    detection_method: Optional[str] = None,
    sampled_frames: Optional[int] = None,
    successful_detections: Optional[int] = None,
    fallback_occurred: Optional[bool] = None,
    fallback_reason: Optional[str] = None,
    tracking_metadata: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update a clip variant record's status, output metadata, or error details."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        fallback_int = (1 if fallback_occurred else 0) if fallback_occurred is not None else None
        cursor.execute(
            """
            UPDATE clip_variants SET
                status = ?,
                output_filename = COALESCE(?, output_filename),
                file_size = COALESCE(?, file_size),
                duration_seconds = COALESCE(?, duration_seconds),
                error_message = ?,
                actual_mode = COALESCE(?, actual_mode),
                detection_method = COALESCE(?, detection_method),
                sampled_frames = COALESCE(?, sampled_frames),
                successful_detections = COALESCE(?, successful_detections),
                fallback_occurred = COALESCE(?, fallback_occurred),
                fallback_reason = COALESCE(?, fallback_reason),
                tracking_metadata = COALESCE(?, tracking_metadata),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (
                status,
                output_filename,
                file_size,
                duration_seconds,
                error_message,
                actual_mode,
                detection_method,
                sampled_frames,
                successful_detections,
                fallback_int,
                fallback_reason,
                tracking_metadata,
                variant_id,
            ),
        )
        cursor.execute("SELECT * FROM clip_variants WHERE id = ?;", (variant_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_clip_variant_by_id(variant_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a clip variant record by its unique variant ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM clip_variants WHERE id = ?;", (variant_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def list_clip_variants_by_clip_id(source_clip_id: str) -> List[Dict[str, Any]]:
    """Retrieve all vertical variant records associated with a source clip ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM clip_variants
            WHERE source_clip_id = ?
            ORDER BY created_at ASC;
            """,
            (source_clip_id,),
        )
        return [dict(row) for row in cursor.fetchall()]


def delete_clip_variant_by_id(variant_id: str) -> bool:
    """Delete a clip variant record by its unique ID. Returns True if deleted."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM clip_variants WHERE id = ?;", (variant_id,))
        return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Phase 5: Subtitles Persistence Helpers
# ---------------------------------------------------------------------------

def create_subtitle_record(
    subtitle_id: str,
    clip_id: str,
    transcript_id: Optional[str],
    subtitle_format: str,
    status: str = "PENDING",
) -> Dict[str, Any]:
    """Insert a new subtitle generation record into SQLite."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM clips WHERE id = ?;", (clip_id,))
        if cursor.fetchone() is None:
            raise LookupError(f"Clip '{clip_id}' does not exist.")

        cursor.execute(
            """
            INSERT INTO subtitles (
                id, clip_id, transcript_id, subtitle_format, status
            )
            VALUES (?, ?, ?, ?, ?);
            """,
            (subtitle_id, clip_id, transcript_id, subtitle_format, status),
        )
        cursor.execute("SELECT * FROM subtitles WHERE id = ?;", (subtitle_id,))
        row = cursor.fetchone()
        return dict(row) if row else {}


def update_subtitle_record(
    subtitle_id: str,
    *,
    status: str,
    stored_filename: Optional[str] = None,
    cue_count: Optional[int] = None,
    file_size: Optional[int] = None,
    error_message: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update a subtitle record's status, file metadata, or error message."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE subtitles SET
                status = ?,
                stored_filename = COALESCE(?, stored_filename),
                cue_count = COALESCE(?, cue_count),
                file_size = COALESCE(?, file_size),
                error_message = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (
                status,
                stored_filename,
                cue_count,
                file_size,
                error_message,
                subtitle_id,
            ),
        )
        cursor.execute("SELECT * FROM subtitles WHERE id = ?;", (subtitle_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_subtitle_by_id(subtitle_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a subtitle record by its unique ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM subtitles WHERE id = ?;", (subtitle_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def list_subtitles_by_clip_id(clip_id: str) -> List[Dict[str, Any]]:
    """Retrieve all subtitle records associated with a clip ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM subtitles
            WHERE clip_id = ?
            ORDER BY created_at ASC;
            """,
            (clip_id,),
        )
        return [dict(row) for row in cursor.fetchall()]


def delete_subtitle_by_id(subtitle_id: str) -> bool:
    """Delete a subtitle record by its unique ID. Returns True if deleted."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM subtitles WHERE id = ?;", (subtitle_id,))
        return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Phase 5: Burned Subtitle Clips Persistence Helpers
# ---------------------------------------------------------------------------

def create_burned_clip_record(
    burned_id: str,
    source_clip_id: str,
    subtitle_id: str,
    video_id: str,
    style_preset: str,
    style_config: Optional[str] = None,
    source_variant_id: Optional[str] = None,
    status: str = "PENDING",
) -> Dict[str, Any]:
    """Insert a new subtitle-burned clip record into SQLite."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM clips WHERE id = ?;", (source_clip_id,))
        if cursor.fetchone() is None:
            raise LookupError(f"Source clip '{source_clip_id}' does not exist.")

        cursor.execute(
            """
            INSERT INTO burned_clips (
                id, source_clip_id, source_variant_id, subtitle_id, video_id,
                style_preset, style_config, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                burned_id,
                source_clip_id,
                source_variant_id,
                subtitle_id,
                video_id,
                style_preset,
                style_config,
                status,
            ),
        )
        cursor.execute("SELECT * FROM burned_clips WHERE id = ?;", (burned_id,))
        row = cursor.fetchone()
        return dict(row) if row else {}


def update_burned_clip_record(
    burned_id: str,
    *,
    status: str,
    output_filename: Optional[str] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
    file_size: Optional[int] = None,
    duration_seconds: Optional[float] = None,
    error_message: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update a burned clip record's status, output metadata, or error message."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE burned_clips SET
                status = ?,
                output_filename = COALESCE(?, output_filename),
                width = COALESCE(?, width),
                height = COALESCE(?, height),
                file_size = COALESCE(?, file_size),
                duration_seconds = COALESCE(?, duration_seconds),
                error_message = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (
                status,
                output_filename,
                width,
                height,
                file_size,
                duration_seconds,
                error_message,
                burned_id,
            ),
        )
        cursor.execute("SELECT * FROM burned_clips WHERE id = ?;", (burned_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_burned_clip_by_id(burned_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a burned clip record by its unique ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM burned_clips WHERE id = ?;", (burned_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def list_burned_clips_by_clip_id(source_clip_id: str) -> List[Dict[str, Any]]:
    """Retrieve all burned clip records associated with a source clip ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM burned_clips
            WHERE source_clip_id = ?
            ORDER BY created_at ASC;
            """,
            (source_clip_id,),
        )
        return [dict(row) for row in cursor.fetchall()]


def delete_burned_clip_by_id(burned_id: str) -> bool:
    """Delete a burned clip record by its unique ID. Returns True if deleted."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM burned_clips WHERE id = ?;", (burned_id,))
        return cursor.rowcount > 0


# ---------------------------------------------------------------------------
# Phase 5: Batch Render Jobs Persistence Helpers
# ---------------------------------------------------------------------------

def create_render_job(
    job_id: str,
    video_id: str,
    items: List[Dict[str, Any]],
    request_config_json: str,
) -> Dict[str, Any]:
    """Atomically create a batch render job and all its clip items."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM videos WHERE id = ?;", (video_id,))
        if cursor.fetchone() is None:
            raise LookupError(f"Video '{video_id}' does not exist.")

        cursor.execute(
            """
            INSERT INTO render_jobs (
                id, video_id, status, total_clips, completed_clips, failed_clips,
                progress_percentage, current_stage, request_config
            )
            VALUES (?, ?, 'queued', ?, 0, 0, 0.0, 'queued', ?);
            """,
            (job_id, video_id, len(items), request_config_json),
        )

        for idx, item in enumerate(items):
            cursor.execute(
                """
                INSERT INTO render_job_items (
                    id, job_id, video_id, candidate_id, item_index,
                    start_time, end_time, status, current_stage
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', 'queued');
                """,
                (
                    item["id"],
                    job_id,
                    video_id,
                    item["candidate_id"],
                    idx,
                    float(item["start_time"]),
                    float(item["end_time"]),
                ),
            )

        cursor.execute("SELECT * FROM render_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else {}


def append_render_job_items(
    job_id: str,
    video_id: str,
    items: List[Dict[str, Any]],
) -> int:
    """
    Append new queued items to an existing batch render job without duplicating
    candidate_ids already present in the job. Returns count of newly inserted items.
    """
    if not items:
        return 0
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT candidate_id, item_index FROM render_job_items WHERE job_id = ?;",
            (job_id,),
        )
        existing_rows = cursor.fetchall()
        existing_cands = {r["candidate_id"] for r in existing_rows}
        next_index = (max((int(r["item_index"]) for r in existing_rows), default=-1)) + 1

        inserted = 0
        for item in items:
            cid = item["candidate_id"]
            if cid in existing_cands:
                continue
            existing_cands.add(cid)
            cursor.execute(
                """
                INSERT INTO render_job_items (
                    id, job_id, video_id, candidate_id, item_index,
                    start_time, end_time, status, current_stage
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', 'queued');
                """,
                (
                    item["id"],
                    job_id,
                    video_id,
                    cid,
                    next_index,
                    float(item["start_time"]),
                    float(item["end_time"]),
                ),
            )
            next_index += 1
            inserted += 1

        if inserted > 0:
            cursor.execute(
                "SELECT COUNT(*) AS cnt FROM render_job_items WHERE job_id = ?;",
                (job_id,),
            )
            total = int(cursor.fetchone()["cnt"])
            cursor.execute(
                "UPDATE render_jobs SET total_clips = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?;",
                (total, job_id),
            )
        return inserted


def get_render_job(job_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a batch render job by ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM render_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


# ---------------------------------------------------------------------------
# Unified Clipping Jobs CRUD Helpers
# ---------------------------------------------------------------------------

def create_clipping_job(
    *,
    job_id: str,
    video_id: str,
    requested_clip_count: int,
) -> tuple[Dict[str, Any], bool]:
    """
    Create a unified clipping job or return an existing active job for the video.
    Returns (job_dict, created_new).
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM videos WHERE id = ?;", (video_id,))
        if cursor.fetchone() is None:
            raise LookupError(f"Video '{video_id}' does not exist.")

        cursor.execute(
            """
            SELECT * FROM clipping_jobs
            WHERE video_id = ? AND status IN ('queued', 'processing')
            ORDER BY created_at DESC LIMIT 1;
            """,
            (video_id,),
        )
        existing = cursor.fetchone()
        if existing is not None:
            return dict(existing), False

        cursor.execute(
            """
            INSERT INTO clipping_jobs (
                id, video_id, requested_clip_count, status, current_stage, progress_percentage
            )
            VALUES (?, ?, ?, 'queued', 'queued', 0.0);
            """,
            (job_id, video_id, requested_clip_count),
        )
        cursor.execute("SELECT * FROM clipping_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row), True


def get_clipping_job(job_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM clipping_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_clipping_job(
    job_id: str,
    *,
    render_job_id: Optional[str] = None,
    found_clip_count: Optional[int] = None,
    status: Optional[str] = None,
    current_stage: Optional[str] = None,
    progress_percentage: Optional[float] = None,
    status_message: Optional[str] = None,
    clear_status_message: bool = False,
    error_message: Optional[str] = None,
    clear_error_message: bool = False,
    chunk_progress_json: Optional[str] = None,
    incremental_progress_json: Optional[str] = None,
    set_started: bool = False,
    set_completed: bool = False,
    clear_completed: bool = False,
) -> Optional[Dict[str, Any]]:
    updates: List[str] = ["updated_at = CURRENT_TIMESTAMP"]
    params: List[Any] = []

    if render_job_id is not None:
        updates.append("render_job_id = ?")
        params.append(render_job_id)
    if found_clip_count is not None:
        updates.append("found_clip_count = ?")
        params.append(found_clip_count)
    if status is not None:
        updates.append("status = ?")
        params.append(status)
    if current_stage is not None:
        updates.append("current_stage = ?")
        params.append(current_stage)
    if progress_percentage is not None:
        updates.append("progress_percentage = ?")
        params.append(max(0.0, min(100.0, float(progress_percentage))))
    if status_message is not None:
        updates.append("status_message = ?")
        params.append(status_message)
    elif clear_status_message:
        updates.append("status_message = NULL")
    if error_message is not None:
        updates.append("error_message = ?")
        params.append(error_message)
    elif clear_error_message:
        updates.append("error_message = NULL")
    if chunk_progress_json is not None:
        updates.append("chunk_progress_json = ?")
        params.append(chunk_progress_json)
    if incremental_progress_json is not None:
        updates.append("incremental_progress_json = ?")
        params.append(incremental_progress_json)
    if set_started:
        updates.append("started_at = COALESCE(started_at, CURRENT_TIMESTAMP)")
    if set_completed:
        updates.append("completed_at = CURRENT_TIMESTAMP")
    elif clear_completed:
        updates.append("completed_at = NULL")

    params.append(job_id)
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            f"UPDATE clipping_jobs SET {', '.join(updates)} WHERE id = ?;",
            tuple(params),
        )
        if cursor.rowcount == 0:
            return None
        cursor.execute("SELECT * FROM clipping_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_render_job_item_by_id(item_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM render_job_items WHERE id = ?;", (item_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_video_status(video_id: str, status: str) -> None:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE videos SET status = ? WHERE id = ?;",
            (status, video_id),
        )


def recover_stale_jobs() -> Dict[str, int]:
    """
    Mark any queued/processing jobs left behind by a previous server crash/restart
    as failed so active-job unique indexes do not block new submissions.
    """
    msg = "Job interrupted by server restart. Please retry."
    counts: Dict[str, int] = {}
    with get_db_connection() as conn:
        cursor = conn.cursor()
        for table in ("clipping_jobs", "transcription_jobs", "render_jobs"):
            if table == "clipping_jobs":
                cursor.execute(
                    f"""
                    UPDATE {table} SET
                        status = 'failed',
                        current_stage = 'failed',
                        error_message = COALESCE(error_message, ?),
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE status IN ('queued', 'processing');
                    """,
                    (msg,),
                )
            elif table == "transcription_jobs":
                cursor.execute(
                    f"""
                    UPDATE {table} SET
                        status = 'failed',
                        current_stage = 'failed',
                        error_message = COALESCE(error_message, ?),
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE status IN ('queued', 'processing');
                    """,
                    (msg,),
                )
            else:
                cursor.execute(
                    f"""
                    UPDATE {table} SET
                        status = 'failed',
                        current_stage = 'failed',
                        error_summary = COALESCE(error_summary, ?),
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE status IN ('queued', 'processing');
                    """,
                    (msg,),
                )
            counts[table] = cursor.rowcount
    return counts


def create_youtube_ingestion_job(
    *,
    job_id: str,
    canonical_url: str,
    video_id: str,
    requested_clip_count: Optional[int] = None,
) -> Tuple[Dict[str, Any], bool]:
    """Create one persistent job per canonical YouTube URL, or reuse its existing job."""
    with get_db_connection() as conn:
        conn.execute("BEGIN IMMEDIATE;")
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM youtube_ingestion_jobs WHERE canonical_url = ?;",
            (canonical_url,),
        )
        existing = cursor.fetchone()
        if existing is not None:
            row = dict(existing)
            existing_count = row["requested_clip_count"]
            if (
                requested_clip_count is not None
                and existing_count is not None
                and int(existing_count) != requested_clip_count
            ):
                raise ValueError(
                    "This YouTube video already has an ingestion job with a different clip count."
                )
            if requested_clip_count is not None and existing_count is None:
                cursor.execute(
                    """
                    UPDATE youtube_ingestion_jobs
                    SET requested_clip_count = ?, auto_start_clipping = 1,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?;
                    """,
                    (requested_clip_count, row["id"]),
                )
                cursor.execute(
                    "SELECT * FROM youtube_ingestion_jobs WHERE id = ?;",
                    (row["id"],),
                )
                updated = cursor.fetchone()
                return dict(updated), False
            return row, False

        cursor.execute(
            """
            INSERT INTO youtube_ingestion_jobs (
                id, canonical_url, video_id, requested_clip_count,
                auto_start_clipping, status, status_message
            )
            VALUES (?, ?, ?, ?, ?, 'queued', 'Preparing YouTube video.');
            """,
            (
                job_id,
                canonical_url,
                video_id,
                requested_clip_count,
                1 if requested_clip_count is not None else 0,
            ),
        )
        cursor.execute(
            "SELECT * FROM youtube_ingestion_jobs WHERE id = ?;",
            (job_id,),
        )
        row = cursor.fetchone()
        return dict(row), True


def get_youtube_ingestion_job(job_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM youtube_ingestion_jobs WHERE id = ?;",
            (job_id,),
        )
        row = cursor.fetchone()
        return dict(row) if row else None


def list_pending_youtube_ingestion_jobs() -> List[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM youtube_ingestion_jobs
            WHERE status = 'queued'
               OR (
                    status = 'ingested'
                    AND auto_start_clipping = 1
                    AND clipping_job_id IS NULL
                    AND error_message IS NULL
               )
            ORDER BY created_at ASC;
            """
        )
        return [dict(row) for row in cursor.fetchall()]


def update_youtube_ingestion_job(
    job_id: str,
    *,
    status: Optional[str] = None,
    downloaded_bytes: Optional[int] = None,
    total_bytes: Optional[int] = None,
    status_message: Optional[str] = None,
    error_message: Optional[str] = None,
    clipping_job_id: Optional[str] = None,
    cancel_requested: Optional[bool] = None,
    clear_progress: bool = False,
    clear_error: bool = False,
    set_completed: bool = False,
) -> Optional[Dict[str, Any]]:
    completed_sql = ", completed_at = CURRENT_TIMESTAMP" if set_completed else ""
    completed_clear_sql = (
        ", completed_at = NULL"
        if status in ("queued", "downloading")
        else ""
    )
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            f"""
            UPDATE youtube_ingestion_jobs SET
                status = COALESCE(?, status),
                downloaded_bytes = {"NULL" if clear_progress else "COALESCE(?, downloaded_bytes)"},
                total_bytes = {"NULL" if clear_progress else "COALESCE(?, total_bytes)"},
                status_message = ?,
                error_message = {"NULL" if clear_error else "COALESCE(?, error_message)"},
                clipping_job_id = COALESCE(?, clipping_job_id),
                cancel_requested = COALESCE(?, cancel_requested),
                updated_at = CURRENT_TIMESTAMP
                {completed_sql}
                {completed_clear_sql}
            WHERE id = ?;
            """,
            (
                status,
                *(() if clear_progress else (downloaded_bytes, total_bytes)),
                status_message,
                *(() if clear_error else (error_message,)),
                clipping_job_id,
                None if cancel_requested is None else (1 if cancel_requested else 0),
                job_id,
            ),
        )
        cursor.execute(
            "SELECT * FROM youtube_ingestion_jobs WHERE id = ?;",
            (job_id,),
        )
        row = cursor.fetchone()
        return dict(row) if row else None


def request_youtube_ingestion_cancellation(job_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE youtube_ingestion_jobs SET
                status = CASE WHEN status = 'queued' THEN 'cancelled' ELSE status END,
                status_message = CASE
                    WHEN status = 'queued' THEN 'Ingestion cancelled.'
                    WHEN status = 'downloading' THEN 'Cancelling YouTube download.'
                    ELSE status_message
                END,
                cancel_requested = 1,
                completed_at = CASE WHEN status = 'queued' THEN CURRENT_TIMESTAMP ELSE completed_at END,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status IN ('queued', 'downloading');
            """,
            (job_id,),
        )
        cursor.execute(
            "SELECT * FROM youtube_ingestion_jobs WHERE id = ?;",
            (job_id,),
        )
        row = cursor.fetchone()
        return dict(row) if row else None


def finish_youtube_ingestion_cancellation(job_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE youtube_ingestion_jobs SET
                status = 'cancelled',
                status_message = 'Ingestion cancelled.',
                downloaded_bytes = NULL,
                total_bytes = NULL,
                completed_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status = 'downloading' AND cancel_requested = 1;
            """,
            (job_id,),
        )
        if cursor.rowcount == 0:
            return None
        cursor.execute(
            "SELECT * FROM youtube_ingestion_jobs WHERE id = ?;",
            (job_id,),
        )
        row = cursor.fetchone()
        return dict(row) if row else None


def retry_youtube_ingestion_job(job_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE youtube_ingestion_jobs SET
                status = 'queued',
                downloaded_bytes = NULL,
                total_bytes = NULL,
                status_message = 'Preparing YouTube video.',
                error_message = NULL,
                cancel_requested = 0,
                completed_at = NULL,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status IN ('failed', 'cancelled');
            """,
            (job_id,),
        )
        cursor.execute(
            "SELECT * FROM youtube_ingestion_jobs WHERE id = ?;",
            (job_id,),
        )
        row = cursor.fetchone()
        return dict(row) if row else None


def recover_stale_youtube_ingestion_jobs() -> int:
    """Requeue downloads interrupted by a server restart and honor saved cancellation requests."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE youtube_ingestion_jobs SET
                status = CASE WHEN cancel_requested = 1 THEN 'cancelled' ELSE 'queued' END,
                status_message = CASE
                    WHEN cancel_requested = 1 THEN 'Ingestion cancelled.'
                    ELSE 'Resuming YouTube download after server restart.'
                END,
                downloaded_bytes = NULL,
                total_bytes = NULL,
                completed_at = CASE
                    WHEN cancel_requested = 1 THEN CURRENT_TIMESTAMP
                    ELSE NULL
                END,
                updated_at = CURRENT_TIMESTAMP
            WHERE status = 'downloading';
            """
        )
        return cursor.rowcount


def get_clipping_job_for_video(video_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM clipping_jobs
            WHERE video_id = ?
            ORDER BY created_at DESC
            LIMIT 1;
            """,
            (video_id,),
        )
        row = cursor.fetchone()
        return dict(row) if row else None


def list_render_job_items(job_id: str) -> List[Dict[str, Any]]:
    """Retrieve all clip items for a batch render job in deterministic order."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM render_job_items
            WHERE job_id = ?
            ORDER BY item_index ASC;
            """,
            (job_id,),
        )
        return [dict(row) for row in cursor.fetchall()]


def count_active_render_jobs() -> int:
    """Count active ('queued' or 'processing') batch render jobs."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM render_jobs WHERE status IN ('queued', 'processing');"
        )
        return int(cursor.fetchone()[0])


def find_active_matching_render_job(
    video_id: str,
    request_config_json: str,
    candidate_intervals: List[Tuple[str, float, float]],
) -> Optional[Dict[str, Any]]:
    """
    Return an existing active ('queued' or 'processing') render job if one
    already exists for the exact same video, config, and candidate intervals.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM render_jobs
            WHERE video_id = ? AND request_config = ? AND status IN ('queued', 'processing')
            ORDER BY created_at DESC;
            """,
            (video_id, request_config_json),
        )
        for row in cursor.fetchall():
            cursor.execute(
                """
                SELECT candidate_id, start_time, end_time FROM render_job_items
                WHERE job_id = ? ORDER BY item_index ASC;
                """,
                (row["id"],),
            )
            existing_intervals = [
                (r["candidate_id"], float(r["start_time"]), float(r["end_time"]))
                for r in cursor.fetchall()
            ]
            if existing_intervals == candidate_intervals:
                return dict(row)
        return None


# ---------------------------------------------------------------------------
# Phase 6: Clip Content Generation Persistence Helpers
# ---------------------------------------------------------------------------

def create_clip_content_record(
    content_id: str,
    video_id: str,
    clip_id: str,
    target_platform: str,
    language: str,
    generation_method: str,
    *,
    candidate_id: Optional[str] = None,
    status: str = "pending",
    title: Optional[str] = None,
    title_style: Optional[str] = None,
    title_variations_json: str = "[]",
    hook: Optional[str] = None,
    is_hook_spoken: bool = False,
    hook_type: Optional[str] = None,
    hook_source_start: Optional[float] = None,
    hook_source_end: Optional[float] = None,
    hook_variations_json: str = "[]",
    caption: Optional[str] = None,
    caption_style: Optional[str] = None,
    caption_variations_json: str = "[]",
    description: Optional[str] = None,
    description_style: Optional[str] = None,
    description_variations_json: str = "[]",
    hashtags_json: str = "[]",
    hashtag_items_json: str = "[]",
    error_message: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Insert a new versioned content record for a rendered clip without
    overwriting previous versions.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM videos WHERE id = ?;", (video_id,))
        if cursor.fetchone() is None:
            raise LookupError(f"Video '{video_id}' does not exist.")
        cursor.execute("SELECT id FROM clips WHERE id = ?;", (clip_id,))
        if cursor.fetchone() is None:
            raise LookupError(f"Clip '{clip_id}' does not exist.")

        cursor.execute(
            """
            SELECT COALESCE(MAX(version_number), 0) + 1 AS next_ver
            FROM clip_contents
            WHERE clip_id = ? AND target_platform = ?;
            """,
            (clip_id, target_platform),
        )
        next_ver = int(cursor.fetchone()["next_ver"])

        cursor.execute(
            """
            INSERT INTO clip_contents (
                id, video_id, clip_id, candidate_id, version_number,
                target_platform, language, generation_method, status,
                title, title_style, title_variations,
                hook, is_hook_spoken, hook_type, hook_source_start, hook_source_end, hook_variations,
                caption, caption_style, caption_variations,
                description, description_style, description_variations,
                hashtags, hashtag_items, error_message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                content_id,
                video_id,
                clip_id,
                candidate_id,
                next_ver,
                target_platform,
                language,
                generation_method,
                status,
                title,
                title_style,
                title_variations_json,
                hook,
                1 if is_hook_spoken else 0,
                hook_type,
                hook_source_start,
                hook_source_end,
                hook_variations_json,
                caption,
                caption_style,
                caption_variations_json,
                description,
                description_style,
                description_variations_json,
                hashtags_json,
                hashtag_items_json,
                error_message,
            ),
        )
        cursor.execute("SELECT * FROM clip_contents WHERE id = ?;", (content_id,))
        row = cursor.fetchone()
        return dict(row) if row else {}


def get_clip_content_by_id(content_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a clip content record by its unique content ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM clip_contents WHERE id = ?;", (content_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def list_clip_contents_by_clip_id(
    clip_id: str,
    target_platform: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Retrieve all content versions for a clip, optionally filtered by platform."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if target_platform is not None:
            cursor.execute(
                """
                SELECT * FROM clip_contents
                WHERE clip_id = ? AND target_platform = ?
                ORDER BY version_number ASC;
                """,
                (clip_id, target_platform),
            )
        else:
            cursor.execute(
                """
                SELECT * FROM clip_contents
                WHERE clip_id = ?
                ORDER BY target_platform ASC, version_number ASC;
                """,
                (clip_id,),
            )
        return [dict(row) for row in cursor.fetchall()]


def delete_clip_content_by_id(content_id: str) -> bool:
    """Delete a clip content record by ID. Returns True if deleted."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM clip_contents WHERE id = ?;", (content_id,))
        return cursor.rowcount > 0


def update_clip_content_selection(
    content_id: str,
    *,
    title: Optional[str] = None,
    title_style: Optional[str] = None,
    hook: Optional[str] = None,
    is_hook_spoken: Optional[bool] = None,
    hook_type: Optional[str] = None,
    hook_source_start: Optional[float] = None,
    hook_source_end: Optional[float] = None,
    caption: Optional[str] = None,
    caption_style: Optional[str] = None,
    description: Optional[str] = None,
    description_style: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Update ONLY the preferred title, hook, caption, and description fields on an
    existing `clip_contents` row, preserving all stored variation lists.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        spoken_int = (1 if is_hook_spoken else 0) if is_hook_spoken is not None else None
        cursor.execute(
            """
            UPDATE clip_contents SET
                title = COALESCE(?, title),
                title_style = COALESCE(?, title_style),
                hook = COALESCE(?, hook),
                is_hook_spoken = COALESCE(?, is_hook_spoken),
                hook_type = COALESCE(?, hook_type),
                hook_source_start = CASE WHEN ? IS NOT NULL THEN ? ELSE hook_source_start END,
                hook_source_end = CASE WHEN ? IS NOT NULL THEN ? ELSE hook_source_end END,
                caption = COALESCE(?, caption),
                caption_style = COALESCE(?, caption_style),
                description = COALESCE(?, description),
                description_style = COALESCE(?, description_style),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (
                title,
                title_style,
                hook,
                spoken_int,
                hook_type,
                hook_type,
                hook_source_start,
                hook_type,
                hook_source_end,
                caption,
                caption_style,
                description,
                description_style,
                content_id,
            ),
        )
        cursor.execute("SELECT * FROM clip_contents WHERE id = ?;", (content_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


# ---------------------------------------------------------------------------
# Phase 6.5: Platform Content Packages Persistence Helpers
# ---------------------------------------------------------------------------

def create_platform_package_record(
    package_id: str,
    video_id: str,
    clip_id: str,
    source_content_id: str,
    source_content_version: int,
    target_platform: str,
    *,
    selected_title: str = "",
    selected_hook: str = "",
    hook_type: Optional[str] = None,
    formatted_caption: str = "",
    formatted_description: str = "",
    hashtags_json: str = "[]",
    combined_text: str = "",
    validation_status: str = "valid",
    validation_warnings_json: str = "[]",
) -> Dict[str, Any]:
    """Insert a new versioned platform-formatted content package without overwriting prior versions."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT COALESCE(MAX(package_version), 0) + 1 AS next_ver
            FROM platform_content_packages
            WHERE clip_id = ? AND target_platform = ?;
            """,
            (clip_id, target_platform),
        )
        next_ver = int(cursor.fetchone()["next_ver"])

        cursor.execute(
            """
            INSERT INTO platform_content_packages (
                id, video_id, clip_id, source_content_id, source_content_version,
                target_platform, package_version, selected_title, selected_hook,
                hook_type, formatted_caption, formatted_description, hashtags,
                combined_text, validation_status, validation_warnings
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                package_id,
                video_id,
                clip_id,
                source_content_id,
                source_content_version,
                target_platform,
                next_ver,
                selected_title,
                selected_hook,
                hook_type,
                formatted_caption,
                formatted_description,
                hashtags_json,
                combined_text,
                validation_status,
                validation_warnings_json,
            ),
        )
        cursor.execute("SELECT * FROM platform_content_packages WHERE id = ?;", (package_id,))
        row = cursor.fetchone()
        return dict(row) if row else {}


def get_platform_package_by_id(package_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a platform content package by ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM platform_content_packages WHERE id = ?;", (package_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def list_platform_packages_by_clip_id(
    clip_id: str,
    target_platform: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """List all platform content packages for a clip, optionally filtered by platform."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        if target_platform is not None:
            cursor.execute(
                """
                SELECT * FROM platform_content_packages
                WHERE clip_id = ? AND target_platform = ?
                ORDER BY package_version ASC;
                """,
                (clip_id, target_platform),
            )
        else:
            cursor.execute(
                """
                SELECT * FROM platform_content_packages
                WHERE clip_id = ?
                ORDER BY target_platform ASC, package_version ASC;
                """,
                (clip_id,),
            )
        return [dict(row) for row in cursor.fetchall()]


def list_platform_packages_by_content_id(source_content_id: str) -> List[Dict[str, Any]]:
    """List all platform content packages derived from a specific content record."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM platform_content_packages
            WHERE source_content_id = ?
            ORDER BY target_platform ASC, package_version ASC;
            """,
            (source_content_id,),
        )
        return [dict(row) for row in cursor.fetchall()]


def update_render_job_state(
    job_id: str,
    *,
    status: Optional[str] = None,
    completed_clips: Optional[int] = None,
    failed_clips: Optional[int] = None,
    progress_percentage: Optional[float] = None,
    current_stage: Optional[str] = None,
    error_summary: Optional[str] = None,
    export_zip_filename: Optional[str] = None,
    export_zip_size: Optional[int] = None,
    set_started: bool = False,
    set_completed: bool = False,
) -> Optional[Dict[str, Any]]:
    """Update batch render job progress, counts, status, or export metadata."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        started_sql = ", started_at = COALESCE(started_at, CURRENT_TIMESTAMP)" if set_started else ""
        completed_sql = ", completed_at = CURRENT_TIMESTAMP" if set_completed else ""
        cursor.execute(
            f"""
            UPDATE render_jobs SET
                status = COALESCE(?, status),
                completed_clips = COALESCE(?, completed_clips),
                failed_clips = COALESCE(?, failed_clips),
                progress_percentage = COALESCE(?, progress_percentage),
                current_stage = COALESCE(?, current_stage),
                error_summary = COALESCE(?, error_summary),
                export_zip_filename = COALESCE(?, export_zip_filename),
                export_zip_size = COALESCE(?, export_zip_size),
                updated_at = CURRENT_TIMESTAMP
                {started_sql}
                {completed_sql}
            WHERE id = ?;
            """,
            (
                status,
                completed_clips,
                failed_clips,
                progress_percentage,
                current_stage,
                error_summary,
                export_zip_filename,
                export_zip_size,
                job_id,
            ),
        )
        cursor.execute("SELECT * FROM render_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


# ---------------------------------------------------------------------------
# Unified Clipping Jobs CRUD Helpers
# ---------------------------------------------------------------------------

def create_clipping_job(
    *,
    job_id: str,
    video_id: str,
    requested_clip_count: int,
) -> tuple[Dict[str, Any], bool]:
    """
    Create a unified clipping job or return an existing active job for the video.
    Returns (job_dict, created_new).
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM videos WHERE id = ?;", (video_id,))
        if cursor.fetchone() is None:
            raise LookupError(f"Video '{video_id}' does not exist.")

        cursor.execute(
            """
            SELECT * FROM clipping_jobs
            WHERE video_id = ? AND status IN ('queued', 'processing')
            ORDER BY created_at DESC LIMIT 1;
            """,
            (video_id,),
        )
        existing = cursor.fetchone()
        if existing is not None:
            return dict(existing), False

        cursor.execute(
            """
            INSERT INTO clipping_jobs (
                id, video_id, requested_clip_count, status, current_stage, progress_percentage
            )
            VALUES (?, ?, ?, 'queued', 'queued', 0.0);
            """,
            (job_id, video_id, requested_clip_count),
        )
        cursor.execute("SELECT * FROM clipping_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row), True


def get_clipping_job(job_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM clipping_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_clipping_job(
    job_id: str,
    *,
    render_job_id: Optional[str] = None,
    found_clip_count: Optional[int] = None,
    status: Optional[str] = None,
    current_stage: Optional[str] = None,
    progress_percentage: Optional[float] = None,
    status_message: Optional[str] = None,
    clear_status_message: bool = False,
    error_message: Optional[str] = None,
    clear_error_message: bool = False,
    chunk_progress_json: Optional[str] = None,
    incremental_progress_json: Optional[str] = None,
    set_started: bool = False,
    set_completed: bool = False,
    clear_completed: bool = False,
) -> Optional[Dict[str, Any]]:
    updates: List[str] = ["updated_at = CURRENT_TIMESTAMP"]
    params: List[Any] = []

    if render_job_id is not None:
        updates.append("render_job_id = ?")
        params.append(render_job_id)
    if found_clip_count is not None:
        updates.append("found_clip_count = ?")
        params.append(found_clip_count)
    if status is not None:
        updates.append("status = ?")
        params.append(status)
    if current_stage is not None:
        updates.append("current_stage = ?")
        params.append(current_stage)
    if progress_percentage is not None:
        updates.append("progress_percentage = ?")
        params.append(max(0.0, min(100.0, float(progress_percentage))))
    if status_message is not None:
        updates.append("status_message = ?")
        params.append(status_message)
    elif clear_status_message:
        updates.append("status_message = NULL")
    if error_message is not None:
        updates.append("error_message = ?")
        params.append(error_message)
    elif clear_error_message:
        updates.append("error_message = NULL")
    if chunk_progress_json is not None:
        updates.append("chunk_progress_json = ?")
        params.append(chunk_progress_json)
    if incremental_progress_json is not None:
        updates.append("incremental_progress_json = ?")
        params.append(incremental_progress_json)
    if set_started:
        updates.append("started_at = COALESCE(started_at, CURRENT_TIMESTAMP)")
    if set_completed:
        updates.append("completed_at = CURRENT_TIMESTAMP")
    elif clear_completed:
        updates.append("completed_at = NULL")

    params.append(job_id)
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            f"UPDATE clipping_jobs SET {', '.join(updates)} WHERE id = ?;",
            tuple(params),
        )
        if cursor.rowcount == 0:
            return None
        cursor.execute("SELECT * FROM clipping_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_render_job_item_by_id(item_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM render_job_items WHERE id = ?;", (item_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_video_status(video_id: str, status: str) -> None:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE videos SET status = ? WHERE id = ?;",
            (status, video_id),
        )


def recover_stale_jobs() -> Dict[str, int]:
    """
    Mark any queued/processing jobs left behind by a previous server crash/restart
    as failed so active-job unique indexes do not block new submissions.
    """
    msg = "Job interrupted by server restart. Please retry."
    counts: Dict[str, int] = {}
    with get_db_connection() as conn:
        cursor = conn.cursor()
        for table in ("clipping_jobs", "transcription_jobs", "render_jobs"):
            if table == "clipping_jobs":
                cursor.execute(
                    f"""
                    UPDATE {table} SET
                        status = 'failed',
                        current_stage = 'failed',
                        error_message = COALESCE(error_message, ?),
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE status IN ('queued', 'processing');
                    """,
                    (msg,),
                )
            elif table == "transcription_jobs":
                cursor.execute(
                    f"""
                    UPDATE {table} SET
                        status = 'failed',
                        current_stage = 'failed',
                        error_message = COALESCE(error_message, ?),
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE status IN ('queued', 'processing');
                    """,
                    (msg,),
                )
            else:
                cursor.execute(
                    f"""
                    UPDATE {table} SET
                        status = 'failed',
                        current_stage = 'failed',
                        error_summary = COALESCE(error_summary, ?),
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE status IN ('queued', 'processing');
                    """,
                    (msg,),
                )
            counts[table] = cursor.rowcount
    return counts


def update_render_job_item(
    item_id: str,
    *,
    status: Optional[str] = None,
    current_stage: Optional[str] = None,
    extracted_clip_id: Optional[str] = None,
    variant_id: Optional[str] = None,
    subtitle_id: Optional[str] = None,
    burned_clip_id: Optional[str] = None,
    final_output_filename: Optional[str] = None,
    final_file_size: Optional[int] = None,
    final_duration_seconds: Optional[float] = None,
    error_message: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Update an individual clip item inside a batch render job."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE render_job_items SET
                status = COALESCE(?, status),
                current_stage = COALESCE(?, current_stage),
                extracted_clip_id = COALESCE(?, extracted_clip_id),
                variant_id = COALESCE(?, variant_id),
                subtitle_id = COALESCE(?, subtitle_id),
                burned_clip_id = COALESCE(?, burned_clip_id),
                final_output_filename = COALESCE(?, final_output_filename),
                final_file_size = COALESCE(?, final_file_size),
                final_duration_seconds = COALESCE(?, final_duration_seconds),
                error_message = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (
                status,
                current_stage,
                extracted_clip_id,
                variant_id,
                subtitle_id,
                burned_clip_id,
                final_output_filename,
                final_file_size,
                final_duration_seconds,
                error_message,
                item_id,
            ),
        )
        cursor.execute("SELECT * FROM render_job_items WHERE id = ?;", (item_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def cancel_queued_render_job(job_id: str) -> Optional[Dict[str, Any]]:
    """Atomically cancel a batch render job and its items only if currently 'queued'."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            UPDATE render_jobs SET
                status = 'cancelled',
                current_stage = 'cancelled',
                completed_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status = 'queued';
            """,
            (job_id,),
        )
        if cursor.rowcount == 0:
            return None
        cursor.execute(
            """
            UPDATE render_job_items SET
                status = 'cancelled',
                current_stage = 'cancelled',
                updated_at = CURRENT_TIMESTAMP
            WHERE job_id = ? AND status = 'queued';
            """,
            (job_id,),
        )
        cursor.execute("SELECT * FROM render_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


# ---------------------------------------------------------------------------
# Unified Clipping Jobs CRUD Helpers
# ---------------------------------------------------------------------------

def create_clipping_job(
    *,
    job_id: str,
    video_id: str,
    requested_clip_count: int,
) -> tuple[Dict[str, Any], bool]:
    """
    Create a unified clipping job or return an existing active job for the video.
    Returns (job_dict, created_new).
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM videos WHERE id = ?;", (video_id,))
        if cursor.fetchone() is None:
            raise LookupError(f"Video '{video_id}' does not exist.")

        cursor.execute(
            """
            SELECT * FROM clipping_jobs
            WHERE video_id = ? AND status IN ('queued', 'processing')
            ORDER BY created_at DESC LIMIT 1;
            """,
            (video_id,),
        )
        existing = cursor.fetchone()
        if existing is not None:
            return dict(existing), False

        cursor.execute(
            """
            INSERT INTO clipping_jobs (
                id, video_id, requested_clip_count, status, current_stage, progress_percentage
            )
            VALUES (?, ?, ?, 'queued', 'queued', 0.0);
            """,
            (job_id, video_id, requested_clip_count),
        )
        cursor.execute("SELECT * FROM clipping_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row), True


def get_clipping_job(job_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM clipping_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_clipping_job(
    job_id: str,
    *,
    render_job_id: Optional[str] = None,
    found_clip_count: Optional[int] = None,
    status: Optional[str] = None,
    current_stage: Optional[str] = None,
    progress_percentage: Optional[float] = None,
    status_message: Optional[str] = None,
    clear_status_message: bool = False,
    error_message: Optional[str] = None,
    clear_error_message: bool = False,
    chunk_progress_json: Optional[str] = None,
    incremental_progress_json: Optional[str] = None,
    set_started: bool = False,
    set_completed: bool = False,
    clear_completed: bool = False,
) -> Optional[Dict[str, Any]]:
    updates: List[str] = ["updated_at = CURRENT_TIMESTAMP"]
    params: List[Any] = []

    if render_job_id is not None:
        updates.append("render_job_id = ?")
        params.append(render_job_id)
    if found_clip_count is not None:
        updates.append("found_clip_count = ?")
        params.append(found_clip_count)
    if status is not None:
        updates.append("status = ?")
        params.append(status)
    if current_stage is not None:
        updates.append("current_stage = ?")
        params.append(current_stage)
    if progress_percentage is not None:
        updates.append("progress_percentage = ?")
        params.append(max(0.0, min(100.0, float(progress_percentage))))
    if status_message is not None:
        updates.append("status_message = ?")
        params.append(status_message)
    elif clear_status_message:
        updates.append("status_message = NULL")
    if error_message is not None:
        updates.append("error_message = ?")
        params.append(error_message)
    elif clear_error_message:
        updates.append("error_message = NULL")
    if chunk_progress_json is not None:
        updates.append("chunk_progress_json = ?")
        params.append(chunk_progress_json)
    if incremental_progress_json is not None:
        updates.append("incremental_progress_json = ?")
        params.append(incremental_progress_json)
    if set_started:
        updates.append("started_at = COALESCE(started_at, CURRENT_TIMESTAMP)")
    if set_completed:
        updates.append("completed_at = CURRENT_TIMESTAMP")
    elif clear_completed:
        updates.append("completed_at = NULL")

    params.append(job_id)
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            f"UPDATE clipping_jobs SET {', '.join(updates)} WHERE id = ?;",
            tuple(params),
        )
        if cursor.rowcount == 0:
            return None
        cursor.execute("SELECT * FROM clipping_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_render_job_item_by_id(item_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM render_job_items WHERE id = ?;", (item_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_video_status(video_id: str, status: str) -> None:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE videos SET status = ? WHERE id = ?;",
            (status, video_id),
        )


def recover_stale_jobs() -> Dict[str, int]:
    """
    Mark any queued/processing jobs left behind by a previous server crash/restart
    as failed so active-job unique indexes do not block new submissions.
    """
    msg = "Job interrupted by server restart. Please retry."
    counts: Dict[str, int] = {}
    with get_db_connection() as conn:
        cursor = conn.cursor()
        for table in ("clipping_jobs", "transcription_jobs", "render_jobs"):
            if table == "clipping_jobs":
                cursor.execute(
                    f"""
                    UPDATE {table} SET
                        status = 'failed',
                        current_stage = 'failed',
                        error_message = COALESCE(error_message, ?),
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE status IN ('queued', 'processing');
                    """,
                    (msg,),
                )
            elif table == "transcription_jobs":
                cursor.execute(
                    f"""
                    UPDATE {table} SET
                        status = 'failed',
                        current_stage = 'failed',
                        error_message = COALESCE(error_message, ?),
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE status IN ('queued', 'processing');
                    """,
                    (msg,),
                )
            else:
                cursor.execute(
                    f"""
                    UPDATE {table} SET
                        status = 'failed',
                        current_stage = 'failed',
                        error_summary = COALESCE(error_summary, ?),
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE status IN ('queued', 'processing');
                    """,
                    (msg,),
                )
            counts[table] = cursor.rowcount
    return counts


def requeue_failed_render_job_items(job_id: str) -> Optional[Dict[str, Any]]:
    """
    Re-queue ONLY failed items in a 'failed' or 'partially_completed' job,
    preserving all completed items and their outputs.
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM render_jobs WHERE id = ?;", (job_id,))
        job_row = cursor.fetchone()
        if job_row is None:
            return None

        if job_row["status"] not in ("failed", "partially_completed"):
            return None

        cursor.execute(
            """
            UPDATE render_job_items SET
                status = 'queued',
                current_stage = 'queued',
                error_message = NULL,
                updated_at = CURRENT_TIMESTAMP
            WHERE job_id = ? AND status = 'failed';
            """,
            (job_id,),
        )
        if cursor.rowcount == 0:
            return None

        total = max(1, int(job_row["total_clips"]))
        completed = int(job_row["completed_clips"])
        progress = round((completed / total) * 100.0, 2)

        cursor.execute(
            """
            UPDATE render_jobs SET
                status = 'queued',
                failed_clips = 0,
                progress_percentage = ?,
                current_stage = 'queued',
                error_summary = NULL,
                completed_at = NULL,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (progress, job_id),
        )
        cursor.execute("SELECT * FROM render_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


# ---------------------------------------------------------------------------
# Unified Clipping Jobs CRUD Helpers
# ---------------------------------------------------------------------------

def create_clipping_job(
    *,
    job_id: str,
    video_id: str,
    requested_clip_count: int,
) -> tuple[Dict[str, Any], bool]:
    """
    Create a unified clipping job or return an existing active job for the video.
    Returns (job_dict, created_new).
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM videos WHERE id = ?;", (video_id,))
        if cursor.fetchone() is None:
            raise LookupError(f"Video '{video_id}' does not exist.")

        cursor.execute(
            """
            SELECT * FROM clipping_jobs
            WHERE video_id = ? AND status IN ('queued', 'processing')
            ORDER BY created_at DESC LIMIT 1;
            """,
            (video_id,),
        )
        existing = cursor.fetchone()
        if existing is not None:
            return dict(existing), False

        cursor.execute(
            """
            INSERT INTO clipping_jobs (
                id, video_id, requested_clip_count, status, current_stage, progress_percentage
            )
            VALUES (?, ?, ?, 'queued', 'queued', 0.0);
            """,
            (job_id, video_id, requested_clip_count),
        )
        cursor.execute("SELECT * FROM clipping_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row), True


def get_clipping_job(job_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM clipping_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_clipping_job(
    job_id: str,
    *,
    render_job_id: Optional[str] = None,
    found_clip_count: Optional[int] = None,
    status: Optional[str] = None,
    current_stage: Optional[str] = None,
    progress_percentage: Optional[float] = None,
    status_message: Optional[str] = None,
    clear_status_message: bool = False,
    error_message: Optional[str] = None,
    clear_error_message: bool = False,
    chunk_progress_json: Optional[str] = None,
    incremental_progress_json: Optional[str] = None,
    set_started: bool = False,
    set_completed: bool = False,
    clear_completed: bool = False,
) -> Optional[Dict[str, Any]]:
    updates: List[str] = ["updated_at = CURRENT_TIMESTAMP"]
    params: List[Any] = []

    if render_job_id is not None:
        updates.append("render_job_id = ?")
        params.append(render_job_id)
    if found_clip_count is not None:
        updates.append("found_clip_count = ?")
        params.append(found_clip_count)
    if status is not None:
        updates.append("status = ?")
        params.append(status)
    if current_stage is not None:
        updates.append("current_stage = ?")
        params.append(current_stage)
    if progress_percentage is not None:
        updates.append("progress_percentage = ?")
        params.append(max(0.0, min(100.0, float(progress_percentage))))
    if status_message is not None:
        updates.append("status_message = ?")
        params.append(status_message)
    elif clear_status_message:
        updates.append("status_message = NULL")
    if error_message is not None:
        updates.append("error_message = ?")
        params.append(error_message)
    elif clear_error_message:
        updates.append("error_message = NULL")
    if chunk_progress_json is not None:
        updates.append("chunk_progress_json = ?")
        params.append(chunk_progress_json)
    if incremental_progress_json is not None:
        updates.append("incremental_progress_json = ?")
        params.append(incremental_progress_json)
    if set_started:
        updates.append("started_at = COALESCE(started_at, CURRENT_TIMESTAMP)")
    if set_completed:
        updates.append("completed_at = CURRENT_TIMESTAMP")
    elif clear_completed:
        updates.append("completed_at = NULL")

    params.append(job_id)
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            f"UPDATE clipping_jobs SET {', '.join(updates)} WHERE id = ?;",
            tuple(params),
        )
        if cursor.rowcount == 0:
            return None
        cursor.execute("SELECT * FROM clipping_jobs WHERE id = ?;", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def get_render_job_item_by_id(item_id: str) -> Optional[Dict[str, Any]]:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM render_job_items WHERE id = ?;", (item_id,))
        row = cursor.fetchone()
        return dict(row) if row else None


def update_video_status(video_id: str, status: str) -> None:
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE videos SET status = ? WHERE id = ?;",
            (status, video_id),
        )


def recover_stale_jobs() -> Dict[str, int]:
    """
    Mark any queued/processing jobs left behind by a previous server crash/restart
    as failed so active-job unique indexes do not block new submissions.
    """
    msg = "Job interrupted by server restart. Please retry."
    counts: Dict[str, int] = {}
    with get_db_connection() as conn:
        cursor = conn.cursor()
        for table in ("clipping_jobs", "transcription_jobs", "render_jobs"):
            if table == "clipping_jobs":
                cursor.execute(
                    f"""
                    UPDATE {table} SET
                        status = 'failed',
                        current_stage = 'failed',
                        error_message = COALESCE(error_message, ?),
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE status IN ('queued', 'processing');
                    """,
                    (msg,),
                )
            elif table == "transcription_jobs":
                cursor.execute(
                    f"""
                    UPDATE {table} SET
                        status = 'failed',
                        current_stage = 'failed',
                        error_message = COALESCE(error_message, ?),
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE status IN ('queued', 'processing');
                    """,
                    (msg,),
                )
            else:
                cursor.execute(
                    f"""
                    UPDATE {table} SET
                        status = 'failed',
                        current_stage = 'failed',
                        error_summary = COALESCE(error_summary, ?),
                        completed_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE status IN ('queued', 'processing');
                    """,
                    (msg,),
                )
            counts[table] = cursor.rowcount
    return counts
