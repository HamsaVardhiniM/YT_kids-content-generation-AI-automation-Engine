"""
A tiny SQLite job queue. Every video moves through states:

  generating -> pending_review -> approved -> uploaded
                              (or -> rejected)

The review dashboard only ever touches "pending_review" rows.
The publisher only ever touches "approved" rows.
This separation is what enforces "nothing reaches YouTube without a
human clicking approve" -- it's not just a convention, it's structural.
"""
import sqlite3
import time
from contextlib import contextmanager

from config import DB_PATH


@contextmanager
def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with _conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                topic TEXT,
                description TEXT,
                tags TEXT,
                video_path TEXT,
                thumbnail_path TEXT,
                script_path TEXT,
                status TEXT NOT NULL DEFAULT 'generating',
                youtube_video_id TEXT,
                error TEXT,
                created_at REAL,
                updated_at REAL,
                video_type TEXT NOT NULL DEFAULT 'long',
                part_number INTEGER,
                parent_job_id INTEGER,
                upload_thumbnail INTEGER NOT NULL DEFAULT 1
            )
        """)
        # Safe migration for existing databases
        existing_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(jobs)").fetchall()
        }
        for col, col_def in [
            ("video_type", "TEXT NOT NULL DEFAULT 'long'"),
            ("part_number", "INTEGER"),
            ("parent_job_id", "INTEGER"),
            ("upload_thumbnail", "INTEGER NOT NULL DEFAULT 1"),
        ]:
            if col not in existing_cols:
                conn.execute(f"ALTER TABLE jobs ADD COLUMN {col} {col_def}")


def create_job(title, topic, video_type="long", part_number=None, parent_job_id=None, upload_thumbnail=1):
    with _conn() as conn:
        cur = conn.execute(
            "INSERT INTO jobs (title, topic, status, created_at, updated_at, video_type, part_number, parent_job_id, upload_thumbnail) "
            "VALUES (?, ?, 'generating', ?, ?, ?, ?, ?, ?)",
            (title, topic, time.time(), time.time(), video_type, part_number, parent_job_id, upload_thumbnail),
        )
        return cur.lastrowid


def update_job(job_id, **fields):
    fields["updated_at"] = time.time()
    cols = ", ".join(f"{k} = ?" for k in fields)
    with _conn() as conn:
        conn.execute(f"UPDATE jobs SET {cols} WHERE id = ?", (*fields.values(), job_id))


def get_job(job_id):
    with _conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return dict(row) if row else None


def list_jobs(status=None):
    with _conn() as conn:
        if status:
            rows = conn.execute("SELECT * FROM jobs WHERE status = ? ORDER BY created_at DESC", (status,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]


def mark_failed(job_id, error):
    update_job(job_id, status="failed", error=str(error)[:2000])
