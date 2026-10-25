"""
Lightweight local review dashboard. Run this and open
http://127.0.0.1:5000 in your browser.

This is the entire "human in the loop" step: it lists every video
sitting in "pending_review", lets you play it, and you click Approve
or Reject. Nothing reaches YouTube without passing through here --
the publisher script (orchestrator_publish.py) only ever reads jobs
with status == 'approved'.
"""
from pathlib import Path

from flask import Flask, render_template_string, send_file, redirect, url_for, abort

from config import BASE_DIR
from modules import queue_db
from modules.youtube_uploader import upload_video
from modules.telegram_alerts import notify

app = Flask(__name__)

TEMPLATE = """
<!doctype html>
<html>
<head>
  <title>Kids Content - Review Queue</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 900px; margin: 30px auto; background:#fafafa; }
    .job { background: white; border: 1px solid #ddd; border-radius: 10px; padding: 16px; margin-bottom: 20px; }
    video { width: 100%; border-radius: 8px; background:#000; }
    .title { font-size: 1.2em; font-weight: 600; margin: 6px 0; }
    .meta { color: #666; font-size: 0.9em; margin-bottom: 10px; }
    .btns a { display:inline-block; padding: 8px 16px; margin-right: 10px; border-radius: 6px;
              text-decoration:none; color:white; font-weight:600; }
    .approve { background: #2e7d32; }
    .reject { background: #c62828; }
    .empty { color:#666; text-align:center; margin-top:60px; }
  </style>
</head>
<body>
  <h2>Pending Review ({{ jobs|length }})</h2>
  {% if not jobs %}
    <p class="empty">Nothing waiting right now. Run orchestrator_generate.py to make new videos.</p>
  {% endif %}
  {% for job in jobs %}
    <div class="job">
      <div class="title">{{ job.title }}</div>
      <div class="meta">Topic: {{ job.topic }} &middot; Job #{{ job.id }}</div>
      <video controls preload="metadata" src="{{ url_for('stream_video', job_id=job.id) }}"></video>
      <p>{{ job.description }}</p>
      <div class="meta">Tags: {{ job.tags }}</div>
      <div class="btns">
        <a class="approve" href="{{ url_for('approve', job_id=job.id) }}">✅ Approve &amp; publish now</a>
        <a class="reject" href="{{ url_for('reject', job_id=job.id) }}">❌ Reject / discard</a>
      </div>
      <div class="meta">Clicking Approve uploads to YouTube right away -- the page will pause for up to a minute or so while it uploads. That's normal, don't close the tab.</div>
    </div>
  {% endfor %}
</body>
</html>
"""


@app.route("/")
def index():
    jobs = queue_db.list_jobs(status="pending_review")
    return render_template_string(TEMPLATE, jobs=jobs)


def _resolve(stored_path: str) -> Path:
    """
    Resolves a path stored in the database against the project's CURRENT
    location. Works for both new-style relative paths (the normal case
    going forward) and old-style absolute paths from before this fix --
    pathlib's `/` operator ignores the left side entirely when the right
    side is already absolute, so old rows just fall through unchanged
    (still pointing at wherever they originally were, which is correct:
    if that old folder is really gone, there's no path that can fix that).
    """
    return BASE_DIR / stored_path


@app.route("/video/<int:job_id>")
def stream_video(job_id):
    job = queue_db.get_job(job_id)
    if not job or not job["video_path"]:
        abort(404)
    path = _resolve(job["video_path"])
    if not path.exists():
        # Previously this crashed with a raw 500 + full traceback for every
        # single request the browser made (the <video> tag retries a lot).
        # Most commonly this means the job is stale -- generated under a
        # project folder that's since been renamed/moved/deleted -- so fail
        # quietly instead of flooding the terminal.
        print(f"[review_dashboard] job {job_id}: video file not found at {path} -- skipping.")
        abort(404)
    return send_file(path)


@app.route("/approve/<int:job_id>")
def approve(job_id):
    job = queue_db.get_job(job_id)
    if not job:
        abort(404)

    try:
        tags = [t.strip() for t in (job["tags"] or "").split(",") if t.strip()]
        video_id = upload_video(
            video_path=_resolve(job["video_path"]),
            thumbnail_path=_resolve(job["thumbnail_path"]) if job["thumbnail_path"] else None,
            title=job["title"],
            description=job["description"] or "",
            tags=tags,
        )
        queue_db.update_job(job_id, status="uploaded", youtube_video_id=video_id)
        notify(f"📺 Published: \"{job['title']}\" -> https://youtu.be/{video_id}")
    except Exception as e:  # noqa: BLE001
        queue_db.mark_failed(job_id, e)
        notify(f"❌ Upload FAILED for job {job_id} (\"{job['title']}\"): {e}")

    return redirect(url_for("index"))


@app.route("/reject/<int:job_id>")
def reject(job_id):
    queue_db.update_job(job_id, status="rejected")
    return redirect(url_for("index"))


if __name__ == "__main__":
    queue_db.init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)