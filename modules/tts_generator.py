"""
Converts each scene's narration text into an MP3 using edge-tts
(Microsoft Edge's online voices, free and unofficial-but-widely-used,
no API key, no per-request quota in practice).
"""
import asyncio
import subprocess
from pathlib import Path

import edge_tts


async def _synthesize(text: str, voice: str, out_path: Path):
    communicate = edge_tts.Communicate(text, voice, rate="-2%")
    await communicate.save(str(out_path))


def synthesize_scene(text: str, voice: str, out_path: Path):
    asyncio.run(_synthesize(text, voice, out_path))

    if not out_path.exists() or out_path.stat().st_size < 1000:
        size = out_path.stat().st_size if out_path.exists() else 0
        raise RuntimeError(
            f"edge-tts produced a suspiciously small/empty audio file ({size} bytes) at {out_path}. "
            f"This usually means the TTS websocket connection was interrupted mid-stream -- "
            f"check your internet connection, or try upgrading edge-tts again (pip install --upgrade edge-tts)."
        )
    return out_path


def get_audio_duration_seconds(path: Path) -> float:
    """Uses ffprobe (ships with ffmpeg) to get exact duration for timing the video."""
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"ffprobe couldn't read '{path}' (likely a corrupt/incomplete audio file from TTS). "
            f"ffprobe said: {result.stderr.strip()}"
        )
    output = result.stdout.strip()
    if not output:
        raise RuntimeError(f"ffprobe returned no duration for '{path}' -- the file may be empty or corrupt.")
    return float(output)
