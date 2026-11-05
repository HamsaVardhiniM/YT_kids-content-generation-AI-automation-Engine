"""
The one entry point for daily automation -- point Windows Task Scheduler's
"At log on" trigger at this file (see README section 5) and the whole day's
workflow becomes: PC starts -> videos generate in the background -> your
browser opens to the review dashboard automatically -> you click Approve
(which now publishes immediately, see review_dashboard.py) -> done.

Safe to run multiple times in one day (e.g. if you restart your PC): it
only generates once per calendar day, tracked in storage/daily_run_state.json.
If a batch was already generated today, it skips straight to reopening
the dashboard on whatever's still pending.
"""
import json
import threading
import time
import webbrowser
from datetime import date

from config import STORAGE_DIR
from modules import queue_db
from modules.telegram_alerts import notify
import orchestrator_generate
import review_dashboard

STATE_FILE = STORAGE_DIR / "daily_run_state.json"
DASHBOARD_URL = "http://127.0.0.1:5000"


def _already_generated_today() -> bool:
    if not STATE_FILE.exists():
        return False
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return False
    return state.get("last_generated_date") == date.today().isoformat()


def _mark_generated_today():
    STATE_FILE.write_text(
        json.dumps({"last_generated_date": date.today().isoformat()}), encoding="utf-8"
    )


def _open_browser_when_ready():
    # Small delay so the browser doesn't try to load the dashboard a split
    # second before Flask has actually bound the port.
    time.sleep(2)
    webbrowser.open(DASHBOARD_URL)


def main():
    queue_db.init_db()

    # Step 0: Scheduled Storage Maintenance (15-Day Cadence)
    try:
        from storage_cleaner import auto_cleanup_if_due
        cleanup_res = auto_cleanup_if_due(days_interval=15, max_age_days=15)
        if cleanup_res.get("ran"):
            res = cleanup_res["result"]
            print(f"[StorageMaintenance] 15-day cleanup executed: {res['deleted_files']} files removed, {res['freed_mb']} MB freed.")
    except Exception as e:
        print(f"[StorageMaintenance] Storage cleanup check note: {e}")

    if _already_generated_today():
        print(f"Already generated today's batch ({date.today().isoformat()}). Skipping straight to review.")
    else:
        print("Running today's video generation batch...")
        notify("🎬 Starting today's automatic video generation...")
        orchestrator_generate.run_daily_batch()
        _mark_generated_today()

    pending = queue_db.list_jobs(status="pending_review")
    if not pending:
        print("Nothing pending review right now.")
        notify("Today's run finished with nothing pending review -- check the terminal output if that's unexpected.")
        return

    print(f"{len(pending)} video(s) waiting for your review. Opening the dashboard...")
    threading.Thread(target=_open_browser_when_ready, daemon=True).start()
    review_dashboard.app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    main()
