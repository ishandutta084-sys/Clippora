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
