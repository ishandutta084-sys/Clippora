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
    """Initialize SQLite database schema and tables."""
    # Ensure parent storage directory exists
    settings.init_storage()

    with get_db_connection() as conn:
        cursor = conn.cursor()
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
        # Create index on status and created_at for fast lookups
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_videos_created_at ON videos(created_at);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_videos_status ON videos(status);"
        )


def insert_video(
    video_id: str,
    original_filename: str,
    stored_filename: str,
    file_size: int,
    mime_type: str,
    status: str = "UPLOADED",
) -> Dict[str, Any]:
    """Insert a new video record into SQLite using parameterized queries."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO videos (id, original_filename, stored_filename, file_size, mime_type, status)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (video_id, original_filename, stored_filename, file_size, mime_type, status),
        )
        cursor.execute("SELECT * FROM videos WHERE id = ?;", (video_id,))
        row = cursor.fetchone()
        return dict(row) if row else {}


def get_video_by_id(video_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve video record metadata by video ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM videos WHERE id = ?;", (video_id,))
        row = cursor.fetchone()
        return dict(row) if row else None
