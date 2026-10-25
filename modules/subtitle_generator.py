"""
Builds a single .srt file for the whole video, chunking each scene's
narration into short (~5-6 word) phrases -- like the Baby Shark reference
style -- instead of one giant subtitle block covering the whole scene.
That's what was making captions swallow the entire frame before: a single
cue containing 80+ words forces the renderer to wrap it across many lines
and blow up to fill the box.

Each scene's audio duration is split across its chunks proportionally to
word count, which keeps timing reasonably in sync with the narration
without needing word-level TTS timestamps.
"""
import re
from pathlib import Path


def _fmt(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _chunk_text(text: str, max_words: int = 6):
    """Splits on sentence boundaries first (natural pauses), then further
    breaks any long sentence into ~max_words-word pieces on word boundaries."""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    chunks = []
    for sentence in sentences:
        words = sentence.split()
        if not words:
            continue
        for i in range(0, len(words), max_words):
            chunks.append(" ".join(words[i:i + max_words]))
    return chunks or [text.strip()]


def build_srt(scenes_with_durations, out_path: Path, max_words_per_line: int = 6):
    """
    scenes_with_durations: list of (narration_text, duration_seconds)
    """
    lines = []
    idx = 1
    t = 0.0

    for narration, duration in scenes_with_durations:
        chunks = _chunk_text(narration, max_words_per_line)
        total_words = sum(len(c.split()) for c in chunks) or 1
        cursor = t

        for chunk in chunks:
            chunk_words = len(chunk.split())
            chunk_dur = duration * (chunk_words / total_words)
            start, end = cursor, cursor + chunk_dur

            lines.append(str(idx))
            lines.append(f"{_fmt(start)} --> {_fmt(end)}")
            lines.append(chunk)
            lines.append("")

            idx += 1
            cursor = end

        t += duration

    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path
