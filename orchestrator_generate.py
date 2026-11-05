"""
Run this once a day (via Task Scheduler / cron - see README, or via
daily_run.py for the one-click automated flow).

For each of VIDEOS_PER_DAY:
  1. Pick an everyday-mystery question (no repeats within the same batch).
  2. Generate the script (LLM), following the fixed 7-beat episode formula.
  3. Generate narration audio per scene (edge-tts, one consistent voice).
  4. Generate a character-consistent image per scene (Pollinations kontext,
     conditioned on Dada's reference photo), sized to that scene's audio
     duration via Ken Burns in the assembler.
  5. Assemble the final video + burn short, bottom-anchored captions + build
     a thumbnail.
  6. Mark the job "pending_review" -- nothing uploads automatically here.
  7. Send a Telegram ping so you know there's something to review.

Each video is fully isolated in storage/<type>/job_<id>_scene_N.* so a
failure on one doesn't corrupt another, and job status/errors live in
the SQLite queue for the dashboard to show.
"""
import random
import re
import time
import json

from config import (
    VIDEOS_PER_DAY, VIDEO_TARGET_MINUTES, TOPIC_POOL, NARRATOR_VOICE, VISUAL_STYLE,
    SCRIPTS_DIR, AUDIO_DIR, IMAGES_DIR, VIDEOS_DIR, THUMBS_DIR, INTRO_VIDEO_PATH,
    BACKGROUND_MUSIC_PATH, SHORTS_BACKGROUND_MUSIC_PATH, SHORTS_MAX_DURATION, BASE_DIR,
)
from modules import queue_db
from modules.script_generator import generate_script
from modules.tts_generator import synthesize_scene, get_audio_duration_seconds
from modules.image_generator_cloudflare import generate_image
from modules.subtitle_generator import build_srt
from modules.video_assembler import (
    build_scene_clip, concat_clips, burn_subtitles, make_thumbnail, prepend_intro, add_background_music,
    build_short_video, make_short_thumbnail,
)
from modules.telegram_alerts import notify
from modules.topic_pool_manager import topic_pool


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def _pick_questions(n: int):
    """
    Selects n topics using TopicPoolManager with audience-analytics replenishment
    and 100% deduplication (used topics are marked and NEVER repeated).
    Falls back to static pool only if TopicPoolManager fails.
    """
    try:
        chosen = []
        for _ in range(n):
            q = topic_pool.select_and_consume_topic()
            chosen.append(q)
        return chosen
    except Exception as e:
        print(f"[orchestrator] Notice using fallback pool selection ({e})")
        pool = TOPIC_POOL[:]
        random.shuffle(pool)
        return pool[:n]


def generate_one_video(mystery_question: str):
    job_id = queue_db.create_job(title="(generating...)", topic=mystery_question)
    print(f"[job {job_id}] mystery='{mystery_question}'")

    try:
        script = generate_script(mystery_question, VISUAL_STYLE, VIDEO_TARGET_MINUTES)
        title = script["title"]
        slug = _slug(title) or f"job-{job_id}"

        script_path = SCRIPTS_DIR / f"job_{job_id}_{slug}.json"
        script_path.write_text(json.dumps(script, indent=2), encoding="utf-8")
        queue_db.update_job(job_id, title=title, description=script["description"],
                             tags=",".join(script.get("tags", [])), script_path=str(script_path))

        scene_clip_paths = []
        srt_entries = []

        for i, scene in enumerate(script["scenes"]):
            audio_path = AUDIO_DIR / f"job_{job_id}_scene_{i}.mp3"
            synthesize_scene(scene["narration"], NARRATOR_VOICE, audio_path)
            duration = get_audio_duration_seconds(audio_path)

            image_path = IMAGES_DIR / f"job_{job_id}_scene_{i}.jpg"
            generate_image(scene["image_prompt"], image_path, seed=job_id * 100 + i)

            clip_path = VIDEOS_DIR / f"job_{job_id}_scene_{i}.mp4"
            build_scene_clip(image_path, audio_path, duration, clip_path)

            scene_clip_paths.append(clip_path)
            srt_entries.append((scene["narration"], duration))
            print(f"[job {job_id}] scene {i+1}/{len(script['scenes'])} ({scene.get('beat', '?')}) done ({duration:.1f}s)")

        concat_path = VIDEOS_DIR / f"job_{job_id}_concat.mp4"
        concat_clips(scene_clip_paths, concat_path)

        if BACKGROUND_MUSIC_PATH.exists():
            music_path = VIDEOS_DIR / f"job_{job_id}_with_music.mp4"
            add_background_music(concat_path, BACKGROUND_MUSIC_PATH, music_path)
        else:
            print(f"[job {job_id}] no background music file found at {BACKGROUND_MUSIC_PATH.name} -- "
                  f"publishing without it. Add it to the project folder to enable this.")
            music_path = concat_path

        srt_path = VIDEOS_DIR / f"job_{job_id}_captions.srt"
        build_srt(srt_entries, srt_path)

        subtitled_path = VIDEOS_DIR / f"job_{job_id}_{slug}_SUBTITLED.mp4"
        burn_subtitles(music_path, srt_path, subtitled_path)

        final_path = VIDEOS_DIR / f"job_{job_id}_{slug}_FINAL.mp4"
        if INTRO_VIDEO_PATH.exists():
            prepend_intro(INTRO_VIDEO_PATH, subtitled_path, final_path)
        else:
            print(f"[job {job_id}] no intro file found at {INTRO_VIDEO_PATH.name} -- "
                  f"publishing without it. Add it to the project folder to enable this.")
            subtitled_path.replace(final_path)

        thumb_path = THUMBS_DIR / f"job_{job_id}_{slug}_thumb.jpg"
        make_thumbnail(IMAGES_DIR / f"job_{job_id}_scene_0.jpg", title, thumb_path)

        # Stored *relative* to BASE_DIR (not absolute) so the database stays
        # valid if you ever copy/rename/move the project folder -- every
        # reader (review_dashboard.py, orchestrator_publish.py) resolves
        # this back to an absolute path against BASE_DIR at read time.
        queue_db.update_job(job_id, status="pending_review", video_path=str(final_path.relative_to(BASE_DIR)),
                             thumbnail_path=str(thumb_path.relative_to(BASE_DIR)), video_type="long", upload_thumbnail=1)

        # =====================================================================
        # SHORTS GENERATION: Split into 2 shorts (exclude intro video, no extra AI APIs)
        # Part 1: scenes 0..3 (Hook, Guess, Investigation, Wrong Answer)
        # Part 2: scenes 4..6 (Discovery, Aha! science reveal, Wrap-up)
        # =====================================================================
        half_idx = min(4, max(1, len(scene_clip_paths) // 2 + 1))
        parts = [
            (1, scene_clip_paths[:half_idx], srt_entries[:half_idx], IMAGES_DIR / f"job_{job_id}_scene_0.jpg"),
            (2, scene_clip_paths[half_idx:], srt_entries[half_idx:], IMAGES_DIR / f"job_{job_id}_scene_{half_idx}.jpg"),
        ]

        shorts_bgm = SHORTS_BACKGROUND_MUSIC_PATH if SHORTS_BACKGROUND_MUSIC_PATH.exists() else BACKGROUND_MUSIC_PATH
        short_job_ids = []

        for part_num, part_clips, part_srt_entries, first_img in parts:
            try:
                emoji = "🤔" if part_num == 1 else "💡"
                short_title = f"{mystery_question} {emoji} (Part {part_num}) #Shorts"
                if len(short_title) > 95:
                    short_title = f"{mystery_question[:70].strip()}... {emoji} (Part {part_num}) #Shorts"

                short_desc = (
                    f"🐧 Dada's Little Why: {mystery_question} (Part {part_num} of 2)\n\n"
                    f"{'Can Dada and friends solve the everyday mystery? Watch Part 1!' if part_num == 1 else 'Here is the real science explanation revealed!'}\n\n"
                    f"🔗 RELATED VIDEO / FULL EPISODE:\n"
                    f"👉 Watch the FULL 6-minute Episode & Explanation here:\n"
                    f"{{FULL_VIDEO_URL}}\n\n"
                    f"🔔 Subscribe to The Little Why for fun curious stories every day!\n"
                    f"#Shorts #TheLittleWhy #KidsStories #LearningForKids #Animation #Kids"
                )
                short_tags = "shorts,the little why,kids stories,dada,kids animation,learning for kids,curious kids,bedtime stories"

                short_video_path = VIDEOS_DIR / f"job_{job_id}_{slug}_SHORT_PART_{part_num}.mp4"
                short_thumb_path = THUMBS_DIR / f"job_{job_id}_{slug}_SHORT_PART_{part_num}_thumb.jpg"

                print(f"[job {job_id}] assembling Short Part {part_num} (9:16 vertical, upbeat BGM, safe-zone captions)...")
                build_short_video(
                    scene_clip_paths=part_clips,
                    srt_entries=part_srt_entries,
                    topic=mystery_question,
                    part=part_num,
                    music_path=shorts_bgm,
                    out_path=short_video_path,
                    max_duration=SHORTS_MAX_DURATION,
                )

                make_short_thumbnail(
                    image_path=first_img,
                    topic=mystery_question,
                    part=part_num,
                    out_path=short_thumb_path,
                )

                s_id = queue_db.create_job(
                    title=short_title,
                    topic=mystery_question,
                    video_type="short",
                    part_number=part_num,
                    parent_job_id=job_id,
                    upload_thumbnail=0,  # Strategy: skip thumbnail API upload for shorts to protect quota
                )
                queue_db.update_job(
                    s_id,
                    description=short_desc,
                    tags=short_tags,
                    video_path=str(short_video_path.relative_to(BASE_DIR)),
                    thumbnail_path=str(short_thumb_path.relative_to(BASE_DIR)),
                    status="pending_review",
                    video_type="short",
                    part_number=part_num,
                    parent_job_id=job_id,
                    upload_thumbnail=0,
                )
                short_job_ids.append(s_id)
                print(f"[job {job_id}] Short Part {part_num} ready (job {s_id})")

            except Exception as short_err:
                print(f"[job {job_id}] Warning: Failed to assemble Short Part {part_num}: {short_err}")

        notify(f"✅ New episode ready for review: \"{title}\" (job {job_id}) + 2 Shorts (jobs {short_job_ids}). Open review dashboard to approve.")
        return job_id

    except Exception as e:  # noqa: BLE001
        queue_db.mark_failed(job_id, e)
        notify(f"❌ Video generation FAILED for job {job_id}: {e}")
        raise


def run_daily_batch():
    queue_db.init_db()
    print(f"Starting daily generation batch: {VIDEOS_PER_DAY} video(s)")
    questions = _pick_questions(VIDEOS_PER_DAY)
    successes, failures = 0, 0
    for n, question in enumerate(questions):
        try:
            generate_one_video(question)
            successes += 1
        except Exception as e:  # noqa: BLE001
            print(f"Video {n+1} failed: {e}")
            failures += 1
        time.sleep(3)  # small pause between jobs, be polite to the free APIs
    print(f"Batch complete: {successes} succeeded, {failures} failed.")
    notify(f"Daily generation batch complete: {successes} succeeded, {failures} failed.")


if __name__ == "__main__":
    run_daily_batch()