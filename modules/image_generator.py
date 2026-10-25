"""
Generates one illustration per scene.

Uses a single, free, keyless Pollinations endpoint (the "flux" text-to-image
model). The previous version also tried character-reference-conditioned
models ("nanobanana", "kontext") first and fell back to flux on failure --
those were failing consistently (500 errors) and burning through retries,
which was also causing 429 "Too Many Requests" errors that failed whole
videos. Since flux was the only thing actually succeeding, it's now called
directly, which is faster and more reliable.
"""
import time
import urllib.parse

import requests

POLLINATIONS_URL = "https://image.pollinations.ai/prompt/{prompt}"


def _download(url: str, out_path, retries: int, timeout: int) -> None:
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, timeout=timeout)
            if resp.status_code in (401, 402, 403):
                # Not a transient failure -- e.g. a model that needs payment/auth
                # for anonymous use. Retrying won't help; fail fast.
                raise RuntimeError(f"HTTP {resp.status_code} (likely requires payment/auth): {resp.text[:200]}")
            if resp.status_code == 429:
                # Rate limited -- back off longer than a normal transient error.
                last_err = RuntimeError(f"HTTP 429 (rate limited): {resp.text[:200]}")
                time.sleep(15 * attempt)
                continue
            resp.raise_for_status()
            with open(out_path, "wb") as f:
                f.write(resp.content)
            return
        except RuntimeError:
            raise
        except Exception as e:  # noqa: BLE001
            last_err = e
            time.sleep(5 * attempt)
    raise RuntimeError(f"Image generation failed after {retries} attempts: {last_err}")


def _generate_flux(prompt: str, out_path, width: int, height: int, seed, retries: int):
    encoded = urllib.parse.quote(prompt)
    params = {"width": width, "height": height, "nologo": "true", "model": "flux"}
    if seed is not None:
        params["seed"] = seed
    url = POLLINATIONS_URL.format(prompt=encoded) + "?" + urllib.parse.urlencode(params)
    _download(url, out_path, retries, timeout=120)


def generate_image(prompt: str, out_path, width=1280, height=720, seed=None, retries=3):
    """
    Generates the scene image via Pollinations' flux model directly --
    no reference-conditioned model attempts, no fallback chain.
    """
    _generate_flux(prompt, out_path, width, height, seed, retries)
    return out_path