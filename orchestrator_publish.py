"""
With the one-click dashboard flow (daily_run.py), approving a video
uploads it immediately -- so under normal use, nothing ever sits in
"approved" status for this script to find, and that's correct, not a bug.

What this script is actually for now: retrying uploads that generated
successfully but failed to publish (e.g. a network blip, a transient
YouTube API error). Run it any time -- it's a no-op if there's nothing
to retry.
"""
from config import BASE_DIR
from modules import queue_db
from modules.youtube_uploader import upload_video
from modules.telegram_alerts import notify


def _find_retryable_jobs():
    # "approved" covers the legacy manual flow (approve now, batch-publish
    # later). "failed" jobs are only retryable here if they got far enough
    # to have a finished video -- a failure during generation never sets
    # video_path, so this naturally excludes "the story generation broke"
    # jobs and only catches "the video was fine but the upload wasn't."
    approved = queue_db.list_jobs(status="approved")
    failed_with_video = [j for j in queue_db.list_jobs(status="failed") if j.get("video_path")]
    return approved + failed_with_video


def publish_approved():
    queue_db.init_db()
    jobs = _find_retryable_jobs()
    if not jobs:
        print("Nothing to publish or retry right now.")
        return

def _publish_job(job):
    current = queue_db.get_job(job["id"])
    if not current or current.get("status") == "uploaded":
        return current.get("youtube_video_id") if current else None

    # If this is a Short and parent hasn't been uploaded yet, upload parent first!
    if current.get("video_type") == "short":
        parent_id = current.get("parent_job_id")
        if parent_id:
            parent_job = queue_db.get_job(parent_id)
            if parent_job and parent_job.get("status") != "uploaded":
                print(f"[publisher] Short {current['id']} requires parent episode {parent_id} to be uploaded first for the related video link. Uploading parent now...")
                _publish_job(parent_job)

    # Re-fetch after potential parent upload so we have the parent's youtube_video_id
    current = queue_db.get_job(job["id"])
    desc = current["description"] or ""

    if "{FULL_VIDEO_URL}" in desc:
        parent_id = current.get("parent_job_id")
        parent_job = queue_db.get_job(parent_id) if parent_id else None
        if parent_job and parent_job.get("youtube_video_id"):
            full_url = f"https://youtu.be/{parent_job['youtube_video_id']}"
            desc = desc.replace("{FULL_VIDEO_URL}", full_url)
        else:
            print(f"[publisher] Warning: Parent video ID for short {current['id']} not found.")

    tags = [t.strip() for t in (current["tags"] or "").split(",") if t.strip()]
    should_upload_thumb = bool(current.get("upload_thumbnail", 1))

    print(f"Publishing job {current['id']} ({current.get('video_type', 'long')}): {current['title']}")
    video_id = upload_video(
        video_path=BASE_DIR / current["video_path"],
        thumbnail_path=BASE_DIR / current["thumbnail_path"] if current["thumbnail_path"] else None,
        title=current["title"],
        description=desc,
        tags=tags,
        upload_thumbnail=should_upload_thumb,
    )
    queue_db.update_job(current["id"], status="uploaded", youtube_video_id=video_id, description=desc)
    notify(f"📺 Published: \"{current['title']}\" -> https://youtu.be/{video_id}")
    return video_id


def publish_approved():
    queue_db.init_db()
    jobs = _find_retryable_jobs()
    if not jobs:
        print("Nothing to publish or retry right now.")
        return

    # Prioritize long-form episodes first so child shorts can link to their live YouTube URL
    jobs.sort(key=lambda j: 1 if j.get("video_type") == "short" else 0)

    for job in jobs:
        try:
            _publish_job(job)
        except Exception as e:  # noqa: BLE001
            queue_db.mark_failed(job["id"], e)
            notify(f"❌ Upload FAILED for job {job['id']} (\"{job['title']}\"): {e}")


if __name__ == "__main__":
    publish_approved()