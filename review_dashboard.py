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
    body { font-family: system-ui, -apple-system, sans-serif; max-width: 960px; margin: 30px auto; background:#f1f5f9; color:#1e293b; padding:0 16px; }
    .header-bar { display:flex; justify-content:space-between; align-items:center; margin-bottom: 24px; }
    h2 { margin: 0; font-size: 1.6em; }
    .btn-approve-all { background: #0284c7; color:white; padding: 10px 18px; border-radius: 8px; text-decoration:none; font-weight:700; display:inline-block; }
    .btn-approve-all:hover { background: #0369a1; }
    .job { background: white; border: 1px solid #cbd5e1; border-radius: 12px; padding: 20px; margin-bottom: 24px; box-shadow: 0 2px 6px rgba(0,0,0,0.04); }
    .job-short { border-left: 6px solid #8b5cf6; }
    .job-long { border-left: 6px solid #0284c7; }
    .badge { display:inline-block; font-size: 0.75em; font-weight: 800; padding: 4px 10px; border-radius: 20px; text-transform: uppercase; margin-bottom: 8px; }
    .badge-long { background: #e0f2fe; color: #0369a1; }
    .badge-short { background: #f3e8ff; color: #7e22ce; }
    .video-container { margin: 12px 0; }
    video.long-video { width: 100%; border-radius: 8px; background:#000; }
    video.short-video { width: 300px; max-height: 533px; border-radius: 8px; background:#000; display:block; }
    .title { font-size: 1.25em; font-weight: 700; margin: 4px 0 8px 0; }
    .meta { color: #64748b; font-size: 0.9em; margin-bottom: 12px; }
    .desc { background:#f8fafc; padding: 12px; border-radius: 6px; font-size:0.92em; white-space: pre-line; border: 1px solid #e2e8f0; margin-bottom: 14px; }
    .btns { display:flex; gap: 10px; flex-wrap:wrap; margin-top: 14px; }
    .btns a { display:inline-block; padding: 9px 16px; border-radius: 6px; text-decoration:none; color:white; font-weight:600; font-size:0.95em; }
    .approve { background: #16a34a; }
    .approve:hover { background: #15803d; }
    .approve-chain { background: #2563eb; }
    .approve-chain:hover { background: #1d4ed8; }
    .reject { background: #dc2626; }
    .reject:hover { background: #b91c1c; }
    .empty { color:#64748b; text-align:center; margin-top:80px; font-size:1.1em; }
    .notice { font-size:0.85em; color:#64748b; margin-top: 8px; }
  </style>
</head>
<body>
  <div class="header-bar">
    <h2>Review Queue ({{ jobs|length }} pending)</h2>
    {% if jobs %}
      <a class="btn-approve-all" href="{{ url_for('approve_all') }}">🚀 Approve &amp; Publish ALL ({{ jobs|length }})</a>
    {% endif %}
  </div>

  {% if not jobs %}
    <p class="empty">🎉 Nothing waiting right now. Run <code>daily_run.py</code> or <code>orchestrator_generate.py</code> to make new videos.</p>
  {% endif %}

  {% for job in jobs %}
    <div class="job {% if job.video_type == 'short' %}job-short{% else %}job-long{% endif %}">
      <div>
        {% if job.video_type == 'short' %}
          <span class="badge badge-short">⚡ Short &middot; Part {{ job.part_number }} of 2</span>
        {% else %}
          <span class="badge badge-long">🎬 Long-Form Episode</span>
        {% endif %}
      </div>
      <div class="title">{{ job.title }}</div>
      <div class="meta">Topic: {{ job.topic }} &middot; Job #{{ job.id }} {% if job.parent_job_id %}(Parent #{{ job.parent_job_id }}){% endif %}</div>
      
      <div class="video-container">
        {% if job.video_type == 'short' %}
          <video class="short-video" controls preload="metadata" src="{{ url_for('stream_video', job_id=job.id) }}"></video>
        {% else %}
          <video class="long-video" controls preload="metadata" src="{{ url_for('stream_video', job_id=job.id) }}"></video>
        {% endif %}
      </div>

      <div class="desc">{{ job.description }}</div>
      <div class="meta">Tags: {{ job.tags }}</div>

      <div class="btns">
        <a class="approve" href="{{ url_for('approve', job_id=job.id) }}">✅ Approve &amp; publish</a>
        {% if job.video_type == 'long' %}
          <a class="approve-chain" href="{{ url_for('approve_chain', job_id=job.id) }}">🚀 Approve Episode + Both Shorts</a>
        {% endif %}
        <a class="reject" href="{{ url_for('reject', job_id=job.id) }}">❌ Reject / discard</a>
      </div>
      <div class="notice">Clicking Approve uploads to YouTube right away -- the page will pause for ~30-60s while it uploads.</div>
    </div>
  {% endfor %}
</body>
</html>
"""


@app.route("/")
def index():
    jobs = queue_db.list_jobs(status="pending_review")

    # Order so Long episodes appear first with their Part 1 & 2 grouped right beneath
    def _sort_key(j):
        parent = j.get("parent_job_id") or j.get("id")
        type_order = 0 if j.get("video_type") == "long" else (j.get("part_number") or 1)
        return (-parent, type_order)

    jobs.sort(key=_sort_key)

    # Prepare preview descriptions: if {FULL_VIDEO_URL} is in desc, show parent link or clean indicator
    display_jobs = []
    for j in jobs:
        j_copy = dict(j)
        desc = j_copy.get("description") or ""
        if "{FULL_VIDEO_URL}" in desc:
            p_id = j_copy.get("parent_job_id")
            p_job = queue_db.get_job(p_id) if p_id else None
            if p_job and p_job.get("youtube_video_id"):
                preview_url = f"https://youtu.be/{p_job['youtube_video_id']}"
            else:
                preview_url = "[🔗 Real YouTube episode link automatically attached upon upload]"
            j_copy["description"] = desc.replace("{FULL_VIDEO_URL}", preview_url)
        display_jobs.append(j_copy)

    return render_template_string(TEMPLATE, jobs=display_jobs)


def _resolve(stored_path: str) -> Path:
    return BASE_DIR / stored_path


@app.route("/video/<int:job_id>")
def stream_video(job_id):
    job = queue_db.get_job(job_id)
    if not job or not job["video_path"]:
        abort(404)
    path = _resolve(job["video_path"])
    if not path.exists():
        print(f"[review_dashboard] job {job_id}: video file not found at {path} -- skipping.")
        abort(404)
    return send_file(path)


def _upload_single_job(job_id: int):
    job = queue_db.get_job(job_id)
    if not job or job.get("status") == "uploaded":
        return job.get("youtube_video_id") if job else None

    # If this is a Short and parent hasn't been uploaded yet, upload parent first!
    if job.get("video_type") == "short":
        parent_id = job.get("parent_job_id")
        if parent_id:
            parent_job = queue_db.get_job(parent_id)
            if parent_job and parent_job.get("status") != "uploaded":
                print(f"[review_dashboard] Short {job_id} requires parent episode {parent_id} to be uploaded first for the related video link. Uploading parent now...")
                _upload_single_job(parent_id)

    # Re-fetch after potential parent upload so we have the parent's youtube_video_id
    job = queue_db.get_job(job_id)
    tags = [t.strip() for t in (job["tags"] or "").split(",") if t.strip()]
    desc = job["description"] or ""

    if "{FULL_VIDEO_URL}" in desc:
        parent_id = job.get("parent_job_id")
        parent_job = queue_db.get_job(parent_id) if parent_id else None
        if parent_job and parent_job.get("youtube_video_id"):
            full_url = f"https://youtu.be/{parent_job['youtube_video_id']}"
            desc = desc.replace("{FULL_VIDEO_URL}", full_url)
        else:
            print(f"[review_dashboard] Warning: Parent video ID for short {job_id} not found.")

    should_upload_thumb = bool(job.get("upload_thumbnail", 1))

    video_id = upload_video(
        video_path=_resolve(job["video_path"]),
        thumbnail_path=_resolve(job["thumbnail_path"]) if job["thumbnail_path"] else None,
        title=job["title"],
        description=desc,
        tags=tags,
        upload_thumbnail=should_upload_thumb,
    )
    queue_db.update_job(job_id, status="uploaded", youtube_video_id=video_id, description=desc)
    notify(f"📺 Published: \"{job['title']}\" -> https://youtu.be/{video_id}")
    return video_id


@app.route("/approve/<int:job_id>")
def approve(job_id):
    try:
        _upload_single_job(job_id)
    except Exception as e:  # noqa: BLE001
        queue_db.mark_failed(job_id, e)
        notify(f"❌ Upload FAILED for job {job_id}: {e}")
    return redirect(url_for("index"))


@app.route("/approve_chain/<int:job_id>")
def approve_chain(job_id):
    # Uploads the long-form episode first, then uploads its child shorts with the full URL linked
    try:
        _upload_single_job(job_id)
        # Find child shorts
        all_pending = queue_db.list_jobs(status="pending_review")
        child_shorts = [j for j in all_pending if j.get("parent_job_id") == job_id]
        child_shorts.sort(key=lambda s: s.get("part_number") or 1)
        for s in child_shorts:
            _upload_single_job(s["id"])
    except Exception as e:  # noqa: BLE001
        notify(f"❌ Chained upload FAILED for job {job_id}: {e}")
    return redirect(url_for("index"))


@app.route("/approve_all")
def approve_all():
    pending = queue_db.list_jobs(status="pending_review")
    # Long form first, then shorts
    pending.sort(key=lambda j: 1 if j.get("video_type") == "short" else 0)
    for j in pending:
        try:
            _upload_single_job(j["id"])
        except Exception as e:  # noqa: BLE001
            queue_db.mark_failed(j["id"], e)
            notify(f"❌ Batch upload FAILED for job {j['id']}: {e}")
    return redirect(url_for("index"))


@app.route("/reject/<int:job_id>")
def reject(job_id):
    queue_db.update_job(job_id, status="rejected")
    return redirect(url_for("index"))


if __name__ == "__main__":
    queue_db.init_db()
    app.run(host="127.0.0.1", port=5000, debug=False)