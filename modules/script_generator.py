"""
Generates one "The Little Why" episode as 7 scenes, one per beat of the
brand's fixed formula (THE WHY -> THE GUESS -> THE INVESTIGATION -> THE
WRONG ANSWER -> THE DISCOVERY -> THE AHA! -> THE LITTLE WHY). Each scene
carries a narration line and an image prompt built from the show's locked
visual style plus whichever cast members appear in that beat.

Uses Groq's free-tier OpenAI-compatible API.
"""
import json
import re

from openai import OpenAI

from config import (
    GROQ_API_KEY, GROQ_MODEL, GROQ_BASE_URL, VIDEO_TARGET_MINUTES,
    CAST, VISUAL_STYLE, EPISODE_BEATS,
)

# Original beat durations from the brand bible, in seconds, summing to 360
# (a 6-minute episode). Other target lengths scale every beat proportionally
# so the formula's *shape* (a long investigation, a short hook, etc.) is
# preserved even for a shorter or longer video.
_BEAT_SECONDS = [15, 30, 105, 30, 90, 60, 30]

CAST_SUMMARY = "\n".join(
    f"- {c['name']}: {c['description']}. Personality: {c['personality']}."
    for c in CAST.values()
)

SYSTEM_PROMPT = f"""You write episodes of "The Little Why," a children's show (ages 3-8) where \
Dada the curious blue penguin and his friends turn an everyday question into a mini-mystery \
adventure and discover the real, simple explanation. You always output ONLY valid JSON, no \
markdown fences, no commentary. Content must be warm, safe, age-appropriate, scientifically \
accurate (simplified for children), and never scary or violent.

THE FIXED CAST (use these characters, don't invent new main characters):
{CAST_SUMMARY}

Dada is the main character and appears in every episode. Quack and the twins Lily & Lala \
appear as his friends and don't need to be in every single scene, but should appear across \
the episode."""

USER_PROMPT_TEMPLATE = """Write an original "The Little Why" episode answering this everyday \
question: {mystery_question}

The episode follows this exact 7-beat structure -- write exactly one scene per beat, in order:
{beats_block}

For each scene, write:
- "beat": the beat name exactly as given above
- "narration": spoken narration for this beat, roughly {words_hint}
- "characters": array of which cast members (from: dada, quack, twins) physically appear in this scene
- "image_prompt": a vivid, concrete description of exactly this moment -- setting, character poses/expressions, what's happening -- written so an illustrator could draw it. Do not restate character appearance (that's added automatically); focus on the ACTION and SETTING of this specific moment. No text or words visible in the image.

Also include at the top level:
- "title": a catchy, specific YouTube-friendly title under 70 characters, built around the question
- "description": a 2-3 sentence YouTube description
- "tags": 5-8 short tag words/phrases
- "answer_summary": the real explanation, in one simple sentence a young child could understand

Output strict JSON:
{{
  "title": "...",
  "description": "...",
  "tags": ["..."],
  "answer_summary": "...",
  "scenes": [
    {{"beat": "...", "narration": "...", "characters": ["dada"], "image_prompt": "..."}}
  ]
}}

Return ONLY the JSON object."""


def _beats_plan(target_minutes: float):
    scale = (target_minutes * 60) / sum(_BEAT_SECONDS)
    lines = []
    hints = []
    for (name, _orig_range, beat_desc), secs in zip(EPISODE_BEATS, _BEAT_SECONDS):
        scaled_secs = secs * scale
        words = max(15, round(scaled_secs * (130 / 60)))
        lines.append(f"{len(lines) + 1}. {name}: {beat_desc}")
        hints.append(f"{name}~{words}w")
    return "\n".join(lines), ", ".join(hints)


def generate_script(mystery_question: str, visual_style: str = VISUAL_STYLE,
                     target_minutes: float = VIDEO_TARGET_MINUTES, max_attempts: int = 3) -> dict:
    if not GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is not set. Add it to your .env file.")

    beats_block, words_hint = _beats_plan(target_minutes)
    client = OpenAI(api_key=GROQ_API_KEY, base_url=GROQ_BASE_URL)

    kwargs = dict(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_PROMPT_TEMPLATE.format(
                mystery_question=mystery_question, beats_block=beats_block, words_hint=words_hint,
            )},
        ],
        temperature=0.9,
        max_tokens=6000,
        response_format={"type": "json_object"},
    )
    if "gpt-oss" in GROQ_MODEL or "qwen3" in GROQ_MODEL:
        kwargs["extra_body"] = {"reasoning_effort": "low"}

    last_err = None
    for attempt in range(1, max_attempts + 1):
        try:
            resp = client.chat.completions.create(**kwargs)
        except Exception as e:  # noqa: BLE001
            last_err = e
            print(f"[script_generator] attempt {attempt}/{max_attempts} failed: {e}")
            continue

        choice = resp.choices[0]
        raw = (choice.message.content or "").strip()

        if not raw:
            last_err = RuntimeError(
                f"Groq returned an empty response (finish_reason={choice.finish_reason!r}, model={GROQ_MODEL!r})."
            )
            print(f"[script_generator] attempt {attempt}/{max_attempts}: {last_err}")
            continue

        raw = re.sub(r"^```(json)?|```$", "", raw, flags=re.MULTILINE).strip()

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            last_err = RuntimeError(f"Groq's response wasn't valid JSON ({e}). First 500 chars:\n{raw[:500]}")
            print(f"[script_generator] attempt {attempt}/{max_attempts}: {last_err}")
            continue

        # Groq's model occasionally wraps its output in a JSON array (e.g.
        # "[{...}]") instead of the requested top-level object, especially
        # when it decides to "explain itself" in an unexpected shape. A bare
        # data.get("scenes") on a list crashes with "'list' object has no
        # attribute 'get'" and kills the whole job -- treat it the same as
        # malformed JSON and retry instead, since a well-formed retry is far
        # more reliable than guessing at how to unwrap an unexpected shape.
        if isinstance(data, list):
            if len(data) == 1 and isinstance(data[0], dict):
                data = data[0]
            else:
                last_err = RuntimeError(
                    f"Groq returned a JSON array instead of the expected object. "
                    f"First 300 chars:\n{raw[:300]}"
                )
                print(f"[script_generator] attempt {attempt}/{max_attempts}: {last_err}")
                continue

        if not isinstance(data, dict) or not data.get("scenes"):
            last_err = ValueError("LLM returned no scenes")
            print(f"[script_generator] attempt {attempt}/{max_attempts}: {last_err}")
            continue

        # Groq's model occasionally drops a required field from one scene
        # object (e.g. skips "image_prompt" entirely on a scene, or leaves
        # "characters" out) rather than getting the whole shape wrong.
        # A bare scene["image_prompt"] below then crashes with a bare
        # KeyError ("'image_prompt'") that kills the whole job. Validate
        # every scene has everything it needs first, and retry the same as
        # any other malformed response if not -- far more reliable than
        # trying to guess/patch in a missing field.
        required_scene_keys = ("beat", "narration", "characters", "image_prompt")
        scenes = data["scenes"]
        if not isinstance(scenes, list):
            last_err = ValueError(f"'scenes' was not a list (got {type(scenes).__name__})")
            print(f"[script_generator] attempt {attempt}/{max_attempts}: {last_err}")
            continue

        invalid = None
        for i, scene in enumerate(scenes):
            if not isinstance(scene, dict):
                invalid = f"scene {i} is not an object (got {type(scene).__name__})"
                break
            missing = [k for k in required_scene_keys if k not in scene]
            if missing:
                invalid = f"scene {i} (beat={scene.get('beat')!r}) is missing: {missing}"
                break
        if invalid:
            last_err = ValueError(f"LLM returned an incomplete scene -- {invalid}")
            print(f"[script_generator] attempt {attempt}/{max_attempts}: {last_err}")
            continue

        # Build each scene's final image prompt: locked visual style + only the
        # cast members actually present in that scene (keeps prompts focused
        # and avoids describing characters who aren't even in the shot).
        for scene in data["scenes"]:
            present = [CAST[k]["description"] for k in scene.get("characters", []) if k in CAST]
            cast_clause = "; ".join(present)
            parts = [scene["image_prompt"]]
            if cast_clause:
                parts.append(cast_clause)
            parts.append(visual_style)
            parts.append("no text, no watermark, no words visible, high quality")
            scene["image_prompt"] = ", ".join(parts)

        data["mystery_question"] = mystery_question
        return data

    raise RuntimeError(f"Script generation failed after {max_attempts} attempts. Last error: {last_err}")