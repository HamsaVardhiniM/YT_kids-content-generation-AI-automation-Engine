"""
Turns (image, audio) pairs per scene into one finished MP4:
  1. Each scene becomes its own clip: a slow Ken Burns pan/zoom on the
     still image, timed exactly to that scene's narration audio.
  2. All scene clips are concatenated in order.
  3. Captions (from subtitle_generator) are burned into the final video.
  4. A thumbnail is generated from the first scene's image + title text.

Everything shells out to ffmpeg/ffprobe, which must be installed and on
PATH (see README for install instructions per OS).
"""
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter

FPS = 25
WIDTH, HEIGHT = 1280, 720

# Max zoom level for the zoom-in/zoom-out effects. Kept fairly mild (15%)
# rather than the old 35% -- a strong zoom reads as dramatic/cinematic,
# which isn't the right feel for a gentle kids' explainer show.
ZOOM_MAX = 1.15
ZOOM_STEP = 0.0007
# Constant zoom level used during the two pan effects -- needs to be > 1.0
# so there's room to slide the crop window left/right without ever
# revealing the image's edge.
PAN_ZOOM_LEVEL = 1.08


def _effect_zoom_in(d_frames):
    z = f"min(zoom+{ZOOM_STEP},{ZOOM_MAX})"
    x = "iw/2-(iw/zoom/2)"
    y = "ih/2-(ih/zoom/2)"
    return z, x, y


def _effect_zoom_out(d_frames):
    # zoompan's "zoom" always starts at 1 and is normally only ever
    # increased frame to frame -- the `if(eq(on,0), ...)` trick forces the
    # very first output frame to start already zoomed in, then every frame
    # after that counts back down, producing a true zoom-out.
    z = f"if(eq(on,0),{ZOOM_MAX},max(zoom-{ZOOM_STEP},1.0))"
    x = "iw/2-(iw/zoom/2)"
    y = "ih/2-(ih/zoom/2)"
    return z, x, y


def _effect_static(d_frames):
    # No motion at all -- a deliberate part of the mix, not just a
    # fallback, so not every single scene in a video is moving.
    return "1", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"


def _effect_pan_left_to_right(d_frames):
    z = str(PAN_ZOOM_LEVEL)
    denom = max(1, d_frames - 1)
    x = f"(iw-iw/zoom)*(on/{denom})"
    y = "ih/2-(ih/zoom/2)"
    return z, x, y


def _effect_pan_right_to_left(d_frames):
    z = str(PAN_ZOOM_LEVEL)
    denom = max(1, d_frames - 1)
    x = f"(iw-iw/zoom)*(1-on/{denom})"
    y = "ih/2-(ih/zoom/2)"
    return z, x, y


# One of these is picked at random for each scene, so a single video mixes
# gentle zoom-ins, zoom-outs, slow pans, and the occasional fully static
# shot -- more visually engaging than one repeated motion for an entire
# video, without ever being fast/jarring (all of these are slow, "Ken
# Burns"-style movements, appropriate for a calm kids' show).
SCENE_MOTION_EFFECTS = [
    _effect_zoom_in,
    _effect_zoom_out,
    _effect_static,
    _effect_pan_left_to_right,
    _effect_pan_right_to_left,
]


def _run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg command failed:\n{' '.join(cmd)}\n\nSTDERR:\n{result.stderr[-3000:]}")
    return result


def build_scene_clip(image_path: Path, audio_path: Path, duration: float, out_path: Path):
    d_frames = max(1, int(duration * FPS))
    effect_fn = random.choice(SCENE_MOTION_EFFECTS)
    z_expr, x_expr, y_expr = effect_fn(d_frames)
    zoompan = (
        f"zoompan=z='{z_expr}':d={d_frames}:"
        f"x='{x_expr}':y='{y_expr}':s={WIDTH}x{HEIGHT}:fps={FPS}"
    )
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", str(image_path),
        "-i", str(audio_path),
        "-vf", zoompan,
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-t", str(duration),
        "-c:a", "aac", "-b:a", "160k",
        "-shortest",
        str(out_path),
    ]
    _run(cmd)
    return out_path


def _get_duration_seconds(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed to read duration of {path}:\n{result.stderr[-1000:]}")
    return float(result.stdout.strip())


def add_background_music(video_path: Path, music_path: Path, out_path: Path,
                          music_volume: float = 0.12):
    """
    Mixes a looping background music track under the episode's existing
    narration audio. Video stream is copied untouched (fast, no
    re-encoding/quality loss on the picture); only the audio is re-encoded.

    - The music file loops (via -stream_loop -1) and is trimmed to exactly
      the episode's duration, whatever that turns out to be per-episode.
    - `music_volume` scales the music's amplitude before mixing (0.12 =
      about -18dB, i.e. clearly audible as a "mild" bed but well under the
      narration). Tune this constant if it ever feels too loud/quiet.
    - `amix ... normalize=0` is deliberate: amix's default behavior scales
      *every* input down (e.g. halves the narration too) to avoid clipping
      when mixing multiple sources -- normalize=0 turns that off so the
      narration stays at full volume, and only the music is pre-attenuated.
    - alimiter at the end is just a safety net against any rare clipping
      from the two signals summing, not something that should normally
      engage given how quiet the music track is relative to speech.
    - A 1s fade-in and 1.5s fade-out on the music (not the narration) avoid
      an abrupt start/stop of the bed at the very edges of the video.
    """
    duration = _get_duration_seconds(video_path)
    fade_out_start = max(0.0, duration - 1.5)

    filter_complex = (
        f"[1:a]atrim=0:{duration},asetpts=PTS-STARTPTS,"
        f"afade=t=in:st=0:d=1,afade=t=out:st={fade_out_start}:d=1.5,"
        f"volume={music_volume}[bg];"
        f"[0:a]volume=1.0[voice];"
        f"[voice][bg]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mixed];"
        f"[mixed]alimiter=limit=0.95[aout]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-stream_loop", "-1", "-i", str(music_path),
        "-filter_complex", filter_complex,
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        str(out_path),
    ]
    _run(cmd)
    return out_path


def concat_clips(clip_paths, out_path: Path):
    list_file = out_path.parent / f"{out_path.stem}_concat_list.txt"
    list_file.write_text("\n".join(f"file '{Path(p).resolve()}'" for p in clip_paths), encoding="utf-8")
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        str(out_path),
    ]
    _run(cmd)
    return out_path


def prepend_intro(intro_path: Path, video_path: Path, out_path: Path):
    """
    Joins the channel's fixed intro clip in front of a finished episode.

    Deliberately re-encodes both inputs to a common video/audio format
    (scaled+padded to WIDTHxHEIGHT, constant FPS, 44.1kHz stereo AAC audio)
    via ffmpeg's concat *filter*, rather than the fast "concat demuxer"
    trick used in concat_clips() above (which requires both files to
    already share identical codec/resolution/frame-rate -- fine for two
    scene clips this same pipeline just generated, but not safe to assume
    for an arbitrary intro file someone recorded separately).
    This means the intro file can later be replaced with a different
    resolution/frame-rate/codec video (same filename) and it'll still
    concatenate correctly without any code changes.
    """
    filter_complex = (
        f"[0:v]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS}[v0];"
        f"[0:a]aformat=sample_rates=44100:channel_layouts=stereo[a0];"
        f"[1:v]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS}[v1];"
        f"[1:a]aformat=sample_rates=44100:channel_layouts=stereo[a1];"
        f"[v0][a0][v1][a1]concat=n=2:v=1:a=1[outv][outa]"
    )
    cmd = [
        "ffmpeg", "-y",
        "-i", str(intro_path),
        "-i", str(video_path),
        "-filter_complex", filter_complex,
        "-map", "[outv]", "-map", "[outa]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k",
        str(out_path),
    ]
    _run(cmd)
    return out_path


def burn_subtitles(video_path: Path, srt_path: Path, out_path: Path):
    # Bottom-anchored, bold, colorful-outline style (no opaque box) -- the
    # kind of clean short-line caption used on Baby Shark / Cocomelon-style
    # kids content, rather than a full-width black bar of text.
    #   Alignment=2      -> bottom-center (libass numpad-style alignment)
    #   BorderStyle=1     -> outline + shadow, NOT an opaque background box
    #   Outline=3         -> thick outline for legibility over any scene
    #   MarginV=70        -> lifts text clear of the very bottom edge
    #   Comic Sans MS     -> rounded, friendly, unmistakably "kids content"
    style = (
        "FontName=Comic Sans MS,FontSize=34,Bold=1,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00B43C1E,"
        "BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginV=70"
    )
    # ffmpeg's subtitles filter splits its own arguments on ":", which collides with a
    # Windows drive letter like "C:". Forward-slashing the path isn't enough on its own --
    # the drive-letter colon must be escaped as "\:" or ffmpeg misreads the whole path.
    srt_arg = str(srt_path).replace("\\", "/").replace(":", "\\:")
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vf", f"subtitles='{srt_arg}':force_style='{style}'",
        "-c:a", "copy",
        str(out_path),
    ]
    _run(cmd)
    return out_path


def make_thumbnail(first_image_path: Path, title: str, out_path: Path):
    img = Image.open(first_image_path).convert("RGB").resize((1280, 720))
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Semi-transparent banner at the bottom for text legibility
    draw.rectangle([(0, 520), (1280, 720)], fill=(0, 0, 0, 140))

    try:
        font = ImageFont.truetype("arialbd.ttf", 54)
    except Exception:
        font = ImageFont.load_default()

    # Simple manual word-wrap so long titles don't run off the thumbnail
    words = title.split()
    lines, current = [], ""
    for w in words:
        trial = f"{current} {w}".strip()
        if draw.textlength(trial, font=font) > 1180:
            lines.append(current)
            current = w
        else:
            current = trial
    lines.append(current)

    y = 540
    for line in lines[:2]:
        draw.text((40, y), line, font=font, fill=(255, 255, 255, 255))
        y += 62

    combined = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    combined.save(out_path, quality=92)
    return out_path


def create_short_header_overlay(topic: str, part: int, out_path: Path):
    """
    Creates a 1080x1920 transparent PNG with a branded, kid-friendly header card
    positioned inside the upper mobile safe-zone (y=200 to 460).
    """
    overlay = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    card_x0, card_y0 = 60, 220
    card_x1, card_y1 = 1020, 480
    draw.rounded_rectangle([(card_x0, card_y0), (card_x1, card_y1)], radius=24,
                           fill=(15, 23, 42, 225), outline=(56, 189, 248, 255), width=3)

    try:
        font_brand = ImageFont.truetype("arialbd.ttf", 36)
        font_part = ImageFont.truetype("arialbd.ttf", 46)
        font_topic = ImageFont.truetype("arial.ttf", 34)
    except Exception:
        font_brand = font_part = font_topic = ImageFont.load_default()

    draw.text((540, 260), "THE LITTLE WHY", font=font_brand, fill=(251, 191, 36), anchor="mm")
    draw.text((540, 325), f"PART {part} OF 2", font=font_part, fill=(255, 255, 255), anchor="mm")

    display_topic = topic[:40].strip() + "..." if len(topic) > 42 else topic
    draw.text((540, 395), display_topic, font=font_topic, fill=(224, 242, 254), anchor="mm")

    overlay.save(out_path, format="PNG")
    return out_path


def make_short_thumbnail(image_path: Path, topic: str, part: int, out_path: Path):
    """
    Builds a 9:16 vertical thumbnail (1080x1920) for YouTube Shorts from the first
    scene image of that part, with channel theme styling and clear 'Part X of ...' text.
    """
    base_img = Image.open(image_path).convert("RGBA")
    bg_w, bg_h = base_img.size
    aspect = bg_w / bg_h
    target_aspect = 1080 / 1920

    if aspect > target_aspect:
        new_h = 1920
        new_w = int(new_h * aspect)
    else:
        new_w = 1080
        new_h = int(new_w / aspect)

    bg = base_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    left = (new_w - 1080) // 2
    top = (new_h - 1920) // 2
    bg = bg.crop((left, top, left + 1080, top + 1920)).filter(ImageFilter.GaussianBlur(radius=25))

    darken = Image.new("RGBA", (1080, 1920), (0, 0, 0, 90))
    bg = Image.alpha_composite(bg, darken)

    main_w = 1080
    main_h = int(main_w / aspect)
    fg = base_img.resize((main_w, main_h), Image.Resampling.LANCZOS)
    y_center = (1920 - main_h) // 2 - 40
    bg.paste(fg, (0, y_center), fg if fg.mode == "RGBA" else None)

    draw = ImageDraw.Draw(bg)
    try:
        font_brand = ImageFont.truetype("arialbd.ttf", 38)
        font_huge_part = ImageFont.truetype("arialbd.ttf", 72)
        font_topic = ImageFont.truetype("arialbd.ttf", 46)
        font_sub = ImageFont.truetype("arial.ttf", 36)
    except Exception:
        font_brand = font_huge_part = font_topic = font_sub = ImageFont.load_default()

    top_card_y0 = y_center - 240
    top_card_y1 = y_center - 30
    draw.rounded_rectangle([(60, top_card_y0), (1020, top_card_y1)], radius=24,
                           fill=(15, 23, 42, 230), outline=(251, 191, 36, 255), width=4)
    draw.text((540, top_card_y0 + 45), "THE LITTLE WHY", font=font_brand, fill=(251, 191, 36), anchor="mm")
    draw.text((540, top_card_y0 + 130), f"PART {part} OF 2", font=font_huge_part, fill=(255, 255, 255), anchor="mm")

    bot_card_y0 = y_center + main_h + 30
    bot_card_y1 = bot_card_y0 + 260
    draw.rounded_rectangle([(60, bot_card_y0), (1020, bot_card_y1)], radius=24,
                           fill=(15, 23, 42, 230), outline=(56, 189, 248, 255), width=4)
    draw.text((540, bot_card_y0 + 45), f"Part {part} of story:", font=font_sub, fill=(148, 163, 184), anchor="mm")

    words = topic.split()
    lines, cur = [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        if draw.textlength(test, font=font_topic) > 880:
            lines.append(cur)
            cur = w
        else:
            cur = test
    if cur:
        lines.append(cur)

    y_text = bot_card_y0 + 120
    for line in lines[:2]:
        draw.text((540, y_text), line, font=font_topic, fill=(255, 255, 255), anchor="mm")
        y_text += 60

    out_rgb = bg.convert("RGB")
    out_rgb.save(out_path, quality=92)
    return out_path


def build_short_video(scene_clip_paths, srt_entries, topic: str, part: int,
                      music_path: Path, out_path: Path, max_duration: float = 178.0):
    """
    Assembles a YouTube Short (Part 1 or Part 2) from a subset of scene clips:
      1. Concatenates the scene clips without intro video.
      2. Enforces duration constraint: strictly <= max_duration (178.0s) so it qualifies as a Short.
      3. Mixes upbeat children's cheerful background music with TTS voice (volume ducking).
      4. Converts 16:9 into 9:16 (1080x1920) with blurred background (no edge bleed/crop cutoff).
      5. Overlays branded top header badge ("Part X of 2").
      6. Burns subtitles in the lower safe zone between the video and mobile controls.
    """
    from modules.subtitle_generator import build_srt

    work_dir = out_path.parent
    base_stem = f"{out_path.stem}_tmp"

    # Step 1: Concat scene clips
    part_concat_path = work_dir / f"{base_stem}_concat.mp4"
    concat_clips(scene_clip_paths, part_concat_path)

    # Step 2: Duration check and speed adjustment if needed
    raw_duration = _get_duration_seconds(part_concat_path)
    if raw_duration > max_duration:
        speed_factor = raw_duration / (max_duration - 2.0)
        print(f"[shorts] Part {part} duration ({raw_duration:.1f}s) exceeds {max_duration}s. "
              f"Adjusting tempo by {speed_factor:.2f}x to guarantee Shorts qualification.")
        adjusted_concat_path = work_dir / f"{base_stem}_speed_adjusted.mp4"
        cmd_speed = [
            "ffmpeg", "-y",
            "-i", str(part_concat_path),
            "-filter_complex",
            f"[0:v]setpts=(1/{speed_factor})*PTS[v];[0:a]atempo={speed_factor}[a]",
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            str(adjusted_concat_path),
        ]
        _run(cmd_speed)
        part_concat_path = adjusted_concat_path

    # Step 3: Mix upbeat background music
    if music_path and music_path.exists():
        part_music_path = work_dir / f"{base_stem}_music.mp4"
        add_background_music(part_concat_path, music_path, part_music_path, music_volume=0.11)
    else:
        part_music_path = part_concat_path

    # Step 4: Vertical 9:16 layout (1080x1920) with blurred background + branded header
    header_path = work_dir / f"{base_stem}_header.png"
    create_short_header_overlay(topic, part, header_path)

    vertical_base_path = work_dir / f"{base_stem}_vertical.mp4"
    filter_complex = (
        "[0:v]split=2[fg][bg];"
        "[bg]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:5[blurred];"
        "[fg]scale=1080:608:force_original_aspect_ratio=decrease,pad=1080:608:(ow-iw)/2:(oh-ih)/2[main];"
        "[blurred][main]overlay=0:656[vbase];"
        "[vbase][1:v]overlay=0:0[outv]"
    )
    cmd_vertical = [
        "ffmpeg", "-y",
        "-i", str(part_music_path),
        "-i", str(header_path),
        "-filter_complex", filter_complex,
        "-map", "[outv]",
        "-map", "0:a",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-shortest",
        str(vertical_base_path),
    ]
    _run(cmd_vertical)

    # Step 5: Burn subtitles in safe zone (MarginV=480)
    part_srt_path = work_dir / f"{base_stem}_captions.srt"
    build_srt(srt_entries, part_srt_path)

    style = (
        "FontName=Comic Sans MS,FontSize=42,Bold=1,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00B43C1E,"
        "BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginV=480"
    )
    srt_arg = str(part_srt_path).replace("\\", "/").replace(":", "\\:")
    cmd_sub = [
        "ffmpeg", "-y",
        "-i", str(vertical_base_path),
        "-vf", f"subtitles='{srt_arg}':force_style='{style}'",
        "-c:a", "copy",
        str(out_path),
    ]
    _run(cmd_sub)

    # Cleanup temporary intermediate files for this short
    for temp_f in [part_concat_path, header_path, vertical_base_path, part_srt_path]:
        try:
            if temp_f.exists() and temp_f != out_path:
                temp_f.unlink(missing_ok=True)
        except Exception:
            pass
    if part_music_path != part_concat_path:
        try:
            part_music_path.unlink(missing_ok=True)
        except Exception:
            pass

    return out_path