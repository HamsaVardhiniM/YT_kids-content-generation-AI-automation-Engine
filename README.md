# Kids Content Automation — Setup & Operation Guide

Daily pipeline: LLM writes a story → free TTS narrates it → free AI images
illustrate each scene → ffmpeg assembles a Ken-Burns-style video with burned
captions → it waits in **your** review queue → you approve with one click →
it uploads to YouTube. Nothing reaches your channel without your approval.

## 1. Install prerequisites (one-time)

**Python 3.10+** — check with `python3 --version`.

**ffmpeg** (does the video work; must be on your system PATH):
- Windows: download from https://www.gyan.dev/ffmpeg/builds/ (get the "essentials" build), unzip, add the `bin` folder to your PATH, restart terminal, verify with `ffmpeg -version`.
- Mac: `brew install ffmpeg`
- Linux: `sudo apt install ffmpeg`

**Python packages:**
```
cd kids_content_automation
python3 -m venv venv
source venv/bin/activate        # Windows:  venv/Scripts/Activate.ps1
pip install -r requirements.txt
```

## 2. Get your free API keys

**Groq (script writing LLM) — free:**
1. Go to https://console.groq.com/keys, sign up, create a key.
2. Copy `.env.example` to `.env` and paste the key into `GROQ_API_KEY`.

**YouTube upload access — free, but takes ~10 minutes to set up:**
1. Go to https://console.cloud.google.com/ → create a new project.
2. Go to "APIs & Services" → "Library" → enable **YouTube Data API v3**.
3. Go to "APIs & Services" → "OAuth consent screen" → set it up as **External**, add your own Google account as a **Test user** (this avoids Google's app-review process since it's just for you).
4. Go to "Credentials" → "Create Credentials" → "OAuth client ID" → Application type **Desktop app**.
5. Download the JSON, rename it to `youtube_client_secret.json`, place it in this project's root folder.
6. Run the one-time login:
   ```
   python -m modules.youtube_uploader
   ```
   A browser window opens — log in with the Google account that owns your YouTube channel and approve access. This creates `youtube_token.json`, which is reused silently from then on (uploads never need a browser again unless you revoke access).

**Telegram alerts — optional but recommended:**
1. Message **@BotFather** on Telegram, send `/newbot`, follow the prompts, copy the token into `TELEGRAM_BOT_TOKEN`.
2. Message your new bot once (anything), then visit `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` in a browser and copy the `"chat":{"id":...}` number into `TELEGRAM_CHAT_ID`.

## 3. Adjust settings

Edit `.env`:
- `VIDEOS_PER_DAY=2` — start here. Raise gradually only once you've confirmed quality and channel standing are solid; see the feasibility notes below before ever approaching double digits.
- `VIDEO_TARGET_MINUTES=6`
- `CHANNEL_MADE_FOR_KIDS=true` — keep this `true` for a children's channel; it's a legal/COPPA declaration, not just a setting.

Edit `config.py` if you want to change the topic list, narrator voices, or visual styles.

## 4. Run it manually first (before scheduling anything)

```
python orchestrator_generate.py       # generates today's videos, ~5-15 min each
python review_dashboard.py            # open http://127.0.0.1:5000, approve/reject
python orchestrator_publish.py        # uploads everything you approved
```

Watch the terminal output on your first run end-to-end to catch any setup issues (missing ffmpeg, bad API key, etc.) before you automate it.

## 5. Automate: one Task Scheduler entry, one click a day

`daily_run.py` is the single entry point: it generates today's videos (skipping generation if it already ran today), then opens the review dashboard in your browser automatically. Approving a video in the dashboard now uploads it immediately — so your entire daily involvement is: **PC starts, wait for the browser tab, click Approve (or Reject) on each video.**

**Windows (Task Scheduler):**
1. Open Task Scheduler → Create Task.
2. General tab: name it something like "Kids Content Daily", and check "Run only when user is logged on."
3. Triggers tab → New → **"At log on"** (specifically for your user account, not "any user").
4. Actions tab → New → "Start a program":
   - Program: `C:\path\to\kids_content_automation\venv\Scripts\python.exe`
   - Arguments: `daily_run.py`
   - Start in: `C:\path\to\kids_content_automation`
5. Save. Log off and back on (or just restart) to test it.

That's the only scheduled task you need now — it replaces the three separate ones from earlier in this guide.

**Notes:**
- The terminal window will stay open running the dashboard's local web server after generation finishes — that's expected, it needs to keep running for you to interact with it. Close it once you're done reviewing for the day, or just leave it; it's lightweight.
- Generation takes several minutes (LLM + TTS + images + assembly for each video), so the browser tab won't pop up the instant you log in — it opens once everything's actually ready.
- If you restart your PC multiple times in one day, it won't generate a second batch — it'll just reopen the dashboard on whatever's still pending.
- Uploading takes 30–90 seconds per video; the page will pause after you click Approve while that happens. That's normal.
- If you'd rather not see a console window at all, you can swap `python.exe` for `pythonw.exe` in step 4 once you're confident it's running reliably — but keep the visible console for now, so you can actually see errors while you're still shaking out the setup.

**Mac/Linux (cron doesn't have a clean "at login" equivalent for a GUI browser to open in your session)** — for this specific one-click-with-a-browser workflow, a login item / startup application pointing at `daily_run.py` is the closer equivalent; the separate-scripts + cron approach from earlier in this guide still works fine too if you'd rather keep generation and review as distinct steps.

## 6. Realistic expectations (please read)

- **This is not "zero maintenance forever."** Free APIs change terms, ffmpeg needs occasional updates, YouTube's upload API can throw errors. Check the Telegram alerts; budget 10-15 minutes a week for upkeep.
- **Free image/TTS APIs can rate-limit or go down.** The pipeline retries and fails loudly (via Telegram) rather than silently uploading something broken — check on it if you get a failure alert.
- **Review every video before approving, especially early on.** AI can produce a subtly wrong "moral," an awkward image, or a mistimed caption. This is content for children — the 30 seconds it takes to skim each video before approving is the most important step in the whole system, not a formality.
- **Scaling volume:** if you want to grow past 2-3/day, do it gradually and keep quality/variety up — re-read the SWOT notes on YouTube's "inauthentic content" policy before pushing volume, since that's what determines whether the channel can be monetized at all, independent of video quality.

## 8. The Little Why brand system (character consistency, style, captions)

This version implements "The Little Why" brand bible instead of generic moral stories:

- **Fixed cast & episode formula** — every episode follows the 7-beat structure (THE WHY → THE GUESS → THE INVESTIGATION → THE WRONG ANSWER → THE DISCOVERY → THE AHA! → THE LITTLE WHY), answering one everyday-mystery question from `config.py`'s `TOPIC_POOL`, starring Dada, Quack, and Lily & Lala.
- **Character consistency** — `assets/characters/*.png` are cropped reference portraits (currently pulled straight from your brand bible infographic — swap them for cleaner official character sheets any time). Every scene image is generated with Pollinations' free `kontext` model, conditioned on Dada's reference photo, instead of hoping a text description reproduces the same face every time. If you want to see how it's doing, check `storage/images/` after a run.
  - **Honest limitation:** kontext conditions on *one* reference image per generation, so Dada stays consistently anchored, but Quack and the twins rely on their detailed text descriptions in `config.py`'s `CAST` dict — a real but lower consistency bar than Dada gets. If this matters a lot to you, the next upgrade path is generating (and reusing) reference images for Quack and the twins too, and picking whichever cast member is most central to a given scene as that scene's anchor.
  - The first time you generate anything, your local character reference images get uploaded once to catbox.moe (a free, keyless file host) so Pollinations can fetch them — this happens automatically and is cached in `storage/character_ref_urls.json`. If you replace a reference image file, it's re-uploaded automatically (cache keys off file content).
- **Locked visual style** — `VISUAL_STYLE` in `config.py` is now a single fixed style description (soft 3D storybook miniature world), not rotated per video, matching the brand rule that the show should look the same every episode.
- **One consistent narrator voice** — `NARRATOR_VOICE` in `config.py`, rather than rotating between voices.
- **Fixed captions** — captions are now short (~5-6 word) timed lines anchored to the bottom of the frame in a bold, rounded, colorful-outline style, instead of one giant block covering the whole scene. If you want to adjust the look further, the style string is in `modules/video_assembler.py`'s `burn_subtitles` function (font, size, colors, position are all there).

If you want to swap the image model or provider later (the brand bible explicitly calls this out as something to benchmark), `modules/image_generator.py` is the only file that needs to change — everything else calls `generate_image()` without caring what's behind it.

## 9. Shorts Auto-Splitting & Upbeat Music (Phase 5)

Each long-form episode generated automatically produces **2 YouTube Shorts** (total 6 videos daily: 2 Longs, 4 Shorts) with **zero extra AI tokens or resource generation**:
- **Clean Story Arc Split**:
  - **Part 1**: Scenes 0–3 (*The Why → The Guess → The Investigation → The Wrong Answer*) — closes on a natural curiosity cliffhanger.
  - **Part 2**: Scenes 4–6 (*The Discovery → The Aha! Science Reveal → The Little Why Wrap-Up*) — resolves the mystery.
- **Shorts Duration Guarantee**: Each Short is capped strictly at $\le 178$ seconds (under YouTube's 180s Shorts limit), automatically tempo-normalized so it is 100% recognized as a Short.
- **No Edge Bleed / Mobile 9:16 Canvas**: Padded and centered on a $1080 \times 1920$ canvas with soft-blurred video background, brand header badge, and bottom-safe-zone captions.
- **Upbeat Cheerful BGM**: Bundled with cheerful, upbeat children's stock music (`Shorts_Background_Music.mp3`) mixed under TTS with volume ducking.
- **Quota Safety**: Automatically skips thumbnail API calls for Shorts (saving 200 quota units/day) while generating custom $1080 \times 1920$ thumbnails for dashboard preview.
- **Audience Conversion**: Shorts descriptions automatically link directly back to the published long-form episode to funnel Shorts viewers into full episode watch hours.

## 10. Analytics Engine, Tight Pool Replenishment & Storage Cleaner (Phase 6)

Adopted from Project 2 (X vs WHY):
- **Tighter Pool (10 Elite Active Topics)**: Replaced the static topic pool with a tight, elite pool of 10 curated everyday science mysteries in `storage/topics/topic_pool.json`.
- **Zero Duplicate Videos**: Once an episode consumes a question, it is marked as `used = True` with a timestamp and never repeated.
- **Auto-Replenishment Flywheel**: Every consumed topic triggers an automated replenishment via `analytics_engine`, keeping the active unplayed pool permanently at 10.
- **Audience Analytics Engine**: Analyzes channel performance metrics (views, likes, comments) from YouTube Data API v3, calculates Outlier Multipliers (OMS), extracts winning categories, and enforces a 4-day theme cooldown to avoid repetitive subjects.
- **15-Day Storage Cleaner**: Automatically scans and purges media assets older than 15 days every 15 days on daily run startup, tracking cadence in `storage/cleanup_state.json` while safeguarding all persistent databases, active review queues, and channel assets.

