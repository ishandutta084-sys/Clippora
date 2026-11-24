import sqlite3
from contextlib import contextmanager
from typing import Optional, Dict, Any, Generator
from app.core.config import settings


@contextmanager
def get_db_connection() -> Generator[sqlite3.Connection, None, None]:
    """Provide a transactional SQLite database connection with row-mapping."""
    conn = sqlite3.connect(settings.db_path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        # Enable WAL mode for better concurrency
        conn.execute("PRAGMA journal_mode=WAL;")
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

        # 4. Create useful indexes for lookups and filtering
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
