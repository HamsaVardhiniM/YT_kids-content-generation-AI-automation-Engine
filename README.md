# 🎬 The Little Why — Autonomous Kids Content Production Pipeline

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)
[![FFmpeg](https://img.shields.io/badge/FFmpeg-Enabled-green.svg)](https://ffmpeg.org/)
[![Groq Cloud](https://img.shields.io/badge/LLM-Groq%20Cloud-orange.svg)](https://groq.com/)
[![YouTube API](https://img.shields.io/badge/YouTube-Data%20API%20v3-red.svg)](https://developers.google.com/youtube/v3)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

An enterprise-grade, end-to-end automated video creation and publishing engine for **"The Little Why"** children's edutainment brand. 

This pipeline autonomously generates everyday science mystery episodes: it writes structured pedagogical scripts, synthesizes child-friendly narration, renders character-consistent illustrated scenes, composes dynamic Ken Burns video with audio ducking, auto-splits long-form episodes into mobile 9:16 Shorts, and presents everything in a human-in-the-loop review dashboard before deploying to YouTube.

---

## 🏗️ System Architecture & Workflow

```
[10-Topic Curated Pool] 
         │ (Consumes topic & enforces 4-day theme cooldown)
         ▼
[Script Generation Engine] (Groq LLM 7-Beat Formula)
         │
         ├──► [Edge-TTS Narration Engine] ──► Timed Narration Audio (.mp3)
         ├──► [Subtitle Engine] ──────────► Child-friendly Styled ASS/SRT
         └──► [Image Engine] (Pollinations / Cloudflare Kontext Model)
                    │ (Conditioned on Dada & Cast reference portraits)
                    ▼
[FFmpeg Video Assembler]
         │ (Applies Ken Burns pan/zoom, burned captions & ducked background music)
         ▼
[Automated Shorts Splitter]
         │ (Auto-slices into Part 1 Curiosity Cliffhanger & Part 2 Science Reveal)
         ▼
[Human-in-the-Loop Web Dashboard (Flask)] ◄── User 1-Click Approve / Reject
         │
         ▼ (Approved)
[YouTube Data API v3 Uploader]
         │ (OAuth 2.0, COPPA Child-Safety Compliance, Custom Thumbnails)
         ▼
[Audience Analytics Engine & 15-Day Storage Cleaner]
```

---

## 🌟 Key Features

### 1. Pedagogical 7-Beat Storytelling Formula
Every episode strictly follows a structured pedagogical flow designed for preschool and early elementary curiosity:
`1. The Why` $\rightarrow$ `2. The Guess` $\rightarrow$ `3. The Investigation` $\rightarrow$ `4. The Wrong Answer` $\rightarrow$ `5. The Discovery` $\rightarrow$ `6. The Aha! (Science Reveal)` $\rightarrow$ `7. The Little Why (Takeaway)`.

### 2. Character Consistency via Reference Conditioning
* Uses reference portraits (`assets/characters/dada_ref.png`, `quack_ref.png`, `twins_ref.png`) to preserve visual continuity across episodes.
* Images are synthesized using reference-guided diffusion models with locked visual styles (soft 3D storybook miniature clay style).

### 3. Dynamic Video Assembly (FFmpeg & Audio DSP)
* **Ken Burns Motion:** Generates smooth, continuous pan-and-zoom animations across static scenes.
* **Smart Audio Ducking:** Automatically compresses and ducks cheerful background music (`Background_Music.mp3`) during narration voiceovers.
* **Child-Centric Subtitles:** Bottom-safe-zone, high-contrast, rounded colorful outlined fonts optimized for young viewers.

### 4. Zero-Token YouTube Shorts Auto-Splitting (Phase 5)
Without calling AI APIs a second time, each long-form episode is automatically converted into **two 9:16 vertical Shorts** ($\le 178$ seconds):
* **Part 1:** Scenes 0–3 (The curiosity cliffhanger).
* **Part 2:** Scenes 4–6 (The scientific resolution).
* Padded onto a blurred $1080 \times 1920$ mobile frame with brand badges and conversion links pointing back to the full episode.

### 5. Human-in-the-Loop Review Dashboard
A local Flask interface (`http://127.0.0.1:5000`) lets the channel owner preview video streams, verify script text, inspect thumbnails, and approve or reject videos with a single click.

### 6. Analytics Flywheel & Self-Healing Topic Pool
* **10-Topic Curated Pool:** Maintains a permanent pool of 10 active everyday science mysteries.
* **Analytics Engine:** Scans YouTube channel performance (views, likes, comments), calculates Outlier Multipliers (OMS), and automatically replenishes consumed topics.
* **15-Day Storage Cleaner:** Scans and purges media older than 15 days on daily startup to prevent disk bloat while safeguarding databases and active review queues.

---

## 📁 Repository Structure

```text
├── assets/                          # Character reference portraits, logos & intro songs
│   ├── characters/                  # Reference images for Dada, Quack & Twins
│   └── TheLittleWhy__IntroSong.mp3  # Official theme music
├── modules/                         # Core functional pipeline modules
│   ├── analytics_engine.py          # YouTube performance metrics & topic replenishment
│   ├── character_refs.py            # Image reference caching & hosting handler
│   ├── image_generator.py           # Multi-provider image synthesis
│   ├── queue_db.py                  # SQLite review queue state management
│   ├── script_generator.py          # Groq LLM prompt orchestration
│   ├── storage_cleaner.py           # 15-day automated cache purging
│   ├── subtitle_generator.py        # Timed SRT/ASS styling generator
│   ├── telegram_alerts.py           # Real-time Telegram notification alerts
│   ├── topic_pool_manager.py        # 10-topic pool manager & cooldown enforcement
│   ├── tts_generator.py             # Edge-TTS speech synthesis
│   ├── video_assembler.py           # FFmpeg compositing & Shorts auto-splitter
│   └── youtube_uploader.py          # YouTube Data API v3 upload & OAuth handler
├── .env.example                     # Environment template (API keys & channel settings)
├── .gitignore                       # Safeguards credentials and video storage
├── Background_Music.mp3             # Royalty-free long-form background track
├── cloudflare_credentials.json.example # Template for Cloudflare API credentials
├── config.py                        # Brand bible parameters, styles & voice settings
├── daily_run.py                     # Master one-click entry point
├── orchestrator_generate.py         # Batch generation pipeline
├── orchestrator_publish.py          # Automated publisher for approved videos
├── requirements.txt                 # Project dependencies
├── review_dashboard.py              # Flask review web application
├── Shorts_Background_Music.mp3      # Upbeat background track for Shorts
└── README.md                        # Project documentation
```

---

## 🚀 Setup & Installation

### 1. Prerequisites
* **Python 3.10+**
* **FFmpeg:** Must be installed and accessible in your system `PATH`.
  * *Windows:* Download essentials build from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) and add `bin/` to system PATH.
  * *Mac:* `brew install ffmpeg`
  * *Linux:* `sudo apt install ffmpeg`

### 2. Environment Setup
```bash
# Clone the repository
git clone https://github.com/HamsaVardhiniM/YT_kids-content-generation-AI-automation-Engine.git
cd YT_kids-content-generation-AI-automation-Engine

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows:
venv\Scripts\activate
# Mac/Linux:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configure API Credentials
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Fill in the configuration variables:
* `GROQ_API_KEY`: Free API key from [Groq Console](https://console.groq.com/keys).
* `YOUTUBE_CLIENT_SECRET_FILE`: Download your OAuth Desktop Client JSON from [Google Cloud Console](https://console.cloud.google.com/) and save as `youtube_client_secret.json`.
* `CHANNEL_MADE_FOR_KIDS=true`: Enforces COPPA compliance tags on all uploads.
* `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID`: (Optional) For real-time mobile failure alerts.

If using Cloudflare Workers AI for image generation, copy `cloudflare_credentials.json.example` to `cloudflare_credentials.json` and insert your credentials:
```bash
cp cloudflare_credentials.json.example cloudflare_credentials.json
```

---

## 🎮 Running the Pipeline

### Option A: The Daily One-Click Workflow
Run the master script:
```bash
python daily_run.py
```
1. Generates today's scheduled long-form episodes and paired Shorts.
2. Automatically launches the review dashboard in your browser (`http://127.0.0.1:5000`).
3. Click **Approve** on any video to trigger an immediate, authenticated YouTube upload.

### Option B: Modular Execution
```bash
# 1. Run generation only
python orchestrator_generate.py

# 2. Launch review dashboard
python review_dashboard.py

# 3. Publish approved queue
python orchestrator_publish.py
```

---

## 🔒 Safety, Compliance & COPPA Standards
* **Human-in-the-Loop:** No generated media is ever pushed directly to the channel without manual human approval in the dashboard.
* **Made for Kids Tagging:** All uploads automatically declare `madeForKids: true` under YouTube's Children's Online Privacy Protection Act (COPPA) guidelines.
* **Content Moderation:** Script prompts enforce strictly positive, scientifically sound, conflict-free, and child-safe themes.

---

## 👤 Author

**Hamsa Vardhini M**  
*Data Science Undergraduate | St. Joseph's College of Engineering, Chennai*  
*Graduation Year: 2026 | CGPA: 9.44*  

* **GitHub:** [@HamsaVardhiniM](https://github.com/HamsaVardhiniM)
* **Repository:** [YT_kids-content-generation-AI-automation-Engine](https://github.com/HamsaVardhiniM/YT_kids-content-generation-AI-automation-Engine)
