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

    for job in jobs:
        try:
            print(f"Publishing job {job['id']}: {job['title']}")
            tags = [t.strip() for t in (job["tags"] or "").split(",") if t.strip()]
            # See review_dashboard.py's _resolve() for why this join is safe
            # for both old absolute-path rows and new relative-path rows.
            video_id = upload_video(
                video_path=BASE_DIR / job["video_path"],
                thumbnail_path=BASE_DIR / job["thumbnail_path"] if job["thumbnail_path"] else None,
                title=job["title"],
                description=job["description"] or "",
                tags=tags,
            )
            queue_db.update_job(job["id"], status="uploaded", youtube_video_id=video_id)
            notify(f"📺 Published: \"{job['title']}\" -> https://youtu.be/{video_id}")
        except Exception as e:  # noqa: BLE001
            queue_db.mark_failed(job["id"], e)
            notify(f"❌ Upload FAILED for job {job['id']} (\"{job['title']}\"): {e}")


if __name__ == "__main__":
    publish_approved()