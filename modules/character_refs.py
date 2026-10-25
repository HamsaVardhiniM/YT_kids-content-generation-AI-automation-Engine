"""
Pollinations' character-consistent image model ("kontext") needs a public
URL for the reference image -- it can't take a local file or base64 blob.
This module uploads your local character reference images to catbox.moe
(a free, keyless, anonymous file host commonly used for exactly this kind
of thing) once, and caches the resulting URL so it's never re-uploaded
unless you replace the file.

If you'd rather host the reference images yourself (e.g. GitHub raw URLs,
Imgur), just skip this module and hardcode the URLs directly in config.py's
CHARACTER_REFERENCE_URLS instead.
"""
import hashlib
import json
from pathlib import Path
from typing import Optional

import requests

from config import STORAGE_DIR, CHARACTER_REFERENCE_IMAGES

CACHE_FILE = STORAGE_DIR / "character_ref_urls.json"


def _load_cache() -> dict:
    if CACHE_FILE.exists():
        try:
            return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return {}
    return {}


def _save_cache(cache: dict):
    CACHE_FILE.write_text(json.dumps(cache, indent=2), encoding="utf-8")


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _upload_to_catbox(path: Path) -> str:
    with open(path, "rb") as f:
        resp = requests.post(
            "https://catbox.moe/user/api.php",
            data={"reqtype": "fileupload"},
            files={"fileToUpload": f},
            timeout=60,
        )
    resp.raise_for_status()
    url = resp.text.strip()
    if not url.startswith("http"):
        raise RuntimeError(f"catbox.moe upload didn't return a usable URL: {url}")
    return url


def get_reference_url(character_key: str) -> Optional[str]:
    """
    Returns a public URL for the given character's reference image,
    uploading it once and caching the result by content hash (so
    replacing the local file automatically triggers a fresh upload).
    Returns None if that character has no reference image configured
    or the file is missing.
    """
    path = CHARACTER_REFERENCE_IMAGES.get(character_key)
    if not path or not Path(path).exists():
        return None

    path = Path(path)
    cache = _load_cache()
    file_key = f"{character_key}:{_file_hash(path)}"

    if file_key in cache:
        return cache[file_key]

    url = _upload_to_catbox(path)
    cache[file_key] = url
    _save_cache(cache)
    print(f"[character_refs] uploaded {character_key} reference -> {url}")
    return url
