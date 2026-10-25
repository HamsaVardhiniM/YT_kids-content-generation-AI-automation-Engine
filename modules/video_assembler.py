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

from PIL import Image, ImageDraw, ImageFont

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