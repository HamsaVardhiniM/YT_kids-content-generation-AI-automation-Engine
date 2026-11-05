"""
Storage Cleaner for Kids Content Automation (The Little Why).
Automates scheduled cleanup of old media assets (videos, thumbnails, images, audio, scripts)
every 15 days to prevent local disk space exhaustion.

Rules & Protections:
1. Deletes ONLY media assets older than max_age_days (default: 15).
2. NEVER touches persistent data stores:
   - storage/topics/ (topic_pool.json)
   - storage/analytics/ (channel_performance.json)
   - storage/queue.db (SQLite database)
   - storage/daily_run_state.json
   - storage/cleanup_state.json
   - storage/character_ref_urls.json
   - Brand assets (assets/, Intro_Full.mp4, Background_Music.mp3, Shorts_Background_Music.mp3)
3. NEVER deletes media files currently linked to jobs in 'pending_review' or 'generating' in queue.db.
4. Auto-cleanup runs every 15 days on daily_run startup, tracking cadence in storage/cleanup_state.json.
"""

from __future__ import annotations
import os
import sys
import time
import json
import logging
import argparse
from pathlib import Path
from datetime import datetime, date, timedelta
from typing import Dict, List, Set, Optional, Any

from config import (
    BASE_DIR, STORAGE_DIR, SCRIPTS_DIR, AUDIO_DIR, IMAGES_DIR,
    VIDEOS_DIR, THUMBS_DIR, DB_PATH, CLEANUP_STATE_FILE,
    TOPIC_POOL_PATH, ANALYTICS_CACHE_FILE
)

logger = logging.getLogger("storage_cleaner")

# Target subdirectories within storage/ to scan for expired media
CLEANUP_DIRS = [
    "videos",
    "thumbnails",
    "images",
    "audio",
    "scripts",
    "temp",
    "cache",
]

# File extensions eligible for cleanup
MEDIA_EXTENSIONS = {
    ".mp4", ".mov", ".avi", ".mkv",
    ".png", ".jpg", ".jpeg", ".webp",
    ".mp3", ".wav", ".aac",
    ".srt", ".txt", ".json"  # scripts and caption files in storage subdirs
}


def get_protected_paths(storage_root: Path = STORAGE_DIR) -> Set[Path]:
    """
    Identifies all files that MUST NEVER be deleted:
    - Queue database and state files
    - Topic pool and analytics cache files
    - Channel intro, music, and character reference files
    - Any media files currently linked to jobs in 'pending_review' or 'generating'
    """
    protected: Set[Path] = set()

    # Core system & persistent data files
    core_files = [
        DB_PATH,
        storage_root / "daily_run_state.json",
        CLEANUP_STATE_FILE,
        TOPIC_POOL_PATH,
        ANALYTICS_CACHE_FILE,
        storage_root / "character_ref_urls.json",
        BASE_DIR / "Intro_Full.mp4",
        BASE_DIR / "Background_Music.mp3",
        BASE_DIR / "Shorts_Background_Music.mp3",
    ]
    for cf in core_files:
        if cf.exists():
            protected.add(cf.resolve())

    # Protect channel assets directory
    assets_dir = BASE_DIR / "assets"
    if assets_dir.exists():
        for f in assets_dir.rglob("*"):
            if f.is_file():
                protected.add(f.resolve())

    # Protect media currently associated with pending_review or generating jobs in queue.db
    try:
        from modules import queue_db
        pending_jobs = queue_db.list_jobs(status="pending_review")
        generating_jobs = queue_db.list_jobs(status="generating")
        for job in (pending_jobs + generating_jobs):
            for key in ("video_path", "thumbnail_path", "script_path"):
                p_str = job.get(key)
                if p_str:
                    p = (BASE_DIR / p_str).resolve()
                    if p.exists():
                        protected.add(p)
    except Exception as e:
        logger.debug(f"[StorageCleaner] Notice reading queue for protected paths: {e}")

    return protected


def cleanup_old_assets(
    storage_root: Path = STORAGE_DIR,
    max_age_days: int = 15,
    dry_run: bool = False
) -> Dict[str, Any]:
    """
    Scans media directories and deletes assets older than max_age_days.
    Returns summary with file count, freed MB, and deleted paths.
    """
    storage_root = Path(storage_root)
    if not storage_root.exists():
        return {
            "status": "skipped",
            "reason": f"Storage root {storage_root} does not exist",
            "deleted_files": 0,
            "freed_bytes": 0,
            "freed_mb": 0.0,
        }

    cutoff_timestamp = time.time() - (max_age_days * 86400)
    protected = get_protected_paths(storage_root)

    deleted_count = 0
    freed_bytes = 0
    deleted_paths: List[str] = []

    for sub_dir_name in CLEANUP_DIRS:
        sub_dir = storage_root / sub_dir_name
        if not sub_dir.exists():
            continue

        for file_path in sub_dir.rglob("*"):
            if not file_path.is_file():
                continue

            # Skip explicitly protected files
            if file_path.resolve() in protected:
                continue

            # Skip extensions not in media extensions
            if file_path.suffix.lower() not in MEDIA_EXTENSIONS:
                continue

            try:
                stat = file_path.stat()
                mtime = stat.st_mtime
                if mtime < cutoff_timestamp:
                    size = stat.st_size
                    if not dry_run:
                        file_path.unlink(missing_ok=True)
                    deleted_count += 1
                    freed_bytes += size
                    deleted_paths.append(str(file_path))
                    logger.debug(f"[{'DRY-RUN' if dry_run else 'DELETED'}] {file_path} ({size} bytes)")
            except Exception as e:
                logger.warning(f"Could not clean file {file_path}: {e}")

    # Clean up empty subdirectories in temp or cache
    for cleanable_name in ["temp", "cache"]:
        target_dir = storage_root / cleanable_name
        if target_dir.exists():
            for folder in sorted(target_dir.rglob("*"), reverse=True):
                if folder.is_dir() and not any(folder.iterdir()):
                    try:
                        if not dry_run:
                            folder.rmdir()
                    except Exception:
                        pass

    freed_mb = round(freed_bytes / (1024 * 1024), 2)
    summary = {
        "status": "success",
        "dry_run": dry_run,
        "max_age_days": max_age_days,
        "deleted_files": deleted_count,
        "freed_bytes": freed_bytes,
        "freed_mb": freed_mb,
        "timestamp": datetime.now().isoformat(),
    }
    logger.info(
        f"[StorageCleaner] {'[DRY-RUN] Would remove' if dry_run else 'Removed'} "
        f"{deleted_count} expired file(s) older than {max_age_days} days ({freed_mb} MB freed)."
    )
    return summary


def auto_cleanup_if_due(
    storage_root: Path = STORAGE_DIR,
    days_interval: int = 15,
    max_age_days: int = 15,
    state_file: Path = CLEANUP_STATE_FILE,
    force: bool = False
) -> Dict[str, Any]:
    """
    Checks if 15 days have elapsed since the last cleanup.
    If due (or if force=True), executes cleanup and records state.
    """
    state_file = Path(state_file)
    last_cleanup_date: Optional[date] = None

    if state_file.exists() and not force:
        try:
            with open(state_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                last_date_str = data.get("last_cleanup_date")
                if last_date_str:
                    last_cleanup_date = date.fromisoformat(last_date_str.split("T")[0])
        except Exception as e:
            logger.debug(f"Could not read cleanup state ({e}); proceeding with check.")

    today = date.today()

    if last_cleanup_date and not force:
        days_since = (today - last_cleanup_date).days
        if days_since < days_interval:
            days_remaining = days_interval - days_since
            return {
                "ran": False,
                "reason": f"Next cleanup due in {days_remaining} day(s) (last cleanup: {last_cleanup_date})",
                "days_remaining": days_remaining,
                "last_cleanup_date": last_cleanup_date.isoformat(),
            }

    # Execute cleanup
    logger.info(
        f"[StorageCleaner] 15-day cleanup cadence triggered (last run: {last_cleanup_date or 'never'}). "
        f"Cleaning assets older than {max_age_days} days..."
    )
    result = cleanup_old_assets(storage_root=storage_root, max_age_days=max_age_days, dry_run=False)

    # Persist state
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_payload = {
        "last_cleanup_date": today.isoformat(),
        "last_cleanup_timestamp": datetime.now().isoformat(),
        "days_interval": days_interval,
        "max_age_days": max_age_days,
        "last_deleted_count": result.get("deleted_files", 0),
        "last_freed_mb": result.get("freed_mb", 0.0),
    }
    try:
        with open(state_file, "w", encoding="utf-8") as f:
            json.dump(state_payload, f, indent=2)
    except Exception as e:
        logger.warning(f"Failed to write cleanup state: {e}")

    return {
        "ran": True,
        "result": result,
    }


def main():
    parser = argparse.ArgumentParser(description="The Little Why - Storage Asset Cleaner (15-Day Cadence)")
    parser.add_argument("--days", type=int, default=15, help="Asset age cutoff in days (default: 15)")
    parser.add_argument("--interval", type=int, default=15, help="Cleanup cadence interval in days (default: 15)")
    parser.add_argument("--force", action="store_true", help="Run cleanup immediately regardless of last date")
    parser.add_argument("--dry-run", action="store_true", help="Simulate cleanup without deleting files")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    if args.dry_run:
        print(f"--- Storage Asset Cleanup DRY-RUN (cutoff: {args.days} days) ---")
        res = cleanup_old_assets(max_age_days=args.days, dry_run=True)
        print(f"Would remove {res['deleted_files']} files, freeing {res['freed_mb']} MB.")
        return

    if args.force:
        print(f"--- Running Forced Storage Asset Cleanup (cutoff: {args.days} days) ---")
        res = auto_cleanup_if_due(days_interval=args.interval, max_age_days=args.days, force=True)
        print(f"Done. Removed {res['result']['deleted_files']} files, freed {res['result']['freed_mb']} MB.")
        return

    res = auto_cleanup_if_due(days_interval=args.interval, max_age_days=args.days)
    if res.get("ran"):
        print(f"Cleanup completed: {res['result']['deleted_files']} files removed, {res['result']['freed_mb']} MB freed.")
    else:
        print(res.get("reason"))


if __name__ == "__main__":
    main()
