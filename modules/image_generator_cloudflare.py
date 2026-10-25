"""
DROP-IN ALTERNATIVE to modules/image_generator.py, using Cloudflare
Workers AI instead of Pollinations. This file does NOT import or touch
anything in the existing image_generator.py -- your current working
pipeline is untouched. Use this only to test.

Why: Pollinations' free "flux" endpoint (what your pipeline uses now) is
free but unreliable at times (random 500s/429s). Cloudflare Workers AI
runs the same class of open models (FLUX-schnell, SDXL) but on Cloudflare's
own infrastructure with a generous, genuinely free daily quota (10,000
"neurons"/day -- roughly 2,000 small 512x512 images, or several hundred at
your 1280x720 size -- way more than the ~14 images/day this pipeline
needs). No GPU needed on your end, runs entirely on Cloudflare's servers.

Note on quality/consistency: this does NOT solve character-face-locking
the way nanobanana/Kontext were supposed to -- it's the same family of
plain text-to-image models as flux. What it fixes is *reliability*: no
more random request failures burning through retries.

--------------------------------------------------------------------------
ONE-TIME SETUP (about 5 minutes, no credit card required)
--------------------------------------------------------------------------
1. Create a free Cloudflare account at https://dash.cloudflare.com/sign-up
   (email + password, that's it -- no card needed for this).

2. Get your Account ID:
   - Log into the Cloudflare dashboard.
   - Click into any part of the site (e.g. "Workers & Pages" in the left
     sidebar) -- the Account ID is shown on the right-hand side of that
     page (or under Home > "Account ID" near the bottom of the sidebar).
   - Copy it, e.g. "a1b2c3d4e5f6...".

3. Create an API Token:
   - Go to https://dash.cloudflare.com/profile/api-tokens
   - Click "Create Token".
   - Click "Custom token" -> "Get started".
   - Under Permissions, add: Account | Workers AI | Read
   - Under Account Resources, select your account.
   - Click "Continue to summary" -> "Create Token".
   - Copy the token shown (you only get to see it once -- if you lose it,
     just make a new one, they're free and unlimited).

4. Save both values so this script can find them. Easiest way on Windows:
   open PowerShell in your project folder and run:

       notepad cloudflare_credentials.json

   Paste this in (with your real values), save, close:

       {
         "account_id": "your-account-id-here",
         "api_token": "your-api-token-here"
       }

   This file is read automatically by the script below. (Alternatively,
   set environment variables CF_ACCOUNT_ID and CF_API_TOKEN instead --
   either way works, the file is just less fiddly on Windows.)

5. IMPORTANT: don't commit cloudflare_credentials.json to git / share it
   publicly -- treat the token like a password. If you're using git, add
   "cloudflare_credentials.json" to your .gitignore.

--------------------------------------------------------------------------
HOW TO TEST THIS WITHOUT TOUCHING YOUR WORKING PIPELINE
--------------------------------------------------------------------------
In a scratch script (not orchestrator_generate.py), run:

    from modules.image_generator_cloudflare import generate_image
    generate_image("Dada the blue penguin standing in a sunny meadow, "
                    "3D storybook style, Pixar-like render", "test.png")

Open test.png and check the quality/style against what Pollinations flux
was giving you. If you're happy with it, swap one line in
orchestrator_generate.py:

    from modules.image_generator_cloudflare import generate_image

instead of:

    from modules.image_generator import generate_image

Same function signature, so nothing else in the pipeline needs to change.
"""
import base64
import json
import time
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image

CF_API_BASE = "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}"

# @cf/black-forest-labs/flux-1-schnell is fast and generally the best
# quality/speed tradeoff on Workers AI right now. Swap if you want to try
# another: @cf/stabilityai/stable-diffusion-xl-base-1.0 (slower, sometimes
# more detailed) or @cf/bytedance/stable-diffusion-xl-lightning (fastest).
#
# IMPORTANT: flux-1-schnell's API only accepts "prompt", "seed", and
# "steps" -- no width/height parameter exists for this model (it always
# renders at a fixed square size). Sending width/height causes a 400 Bad
# Request, since Cloudflare validates the payload strictly against the
# model's schema. We ask for the fixed size and crop/resize to your target
# width/height ourselves after downloading (see _fit_to_size below).
MODEL = "@cf/black-forest-labs/flux-1-schnell"

CREDENTIALS_FILE = Path(__file__).parent.parent / "cloudflare_credentials.json"


def _load_credentials():
    import os

    account_id = os.environ.get("CF_ACCOUNT_ID")
    api_token = os.environ.get("CF_API_TOKEN")
    if account_id and api_token:
        return account_id, api_token

    if CREDENTIALS_FILE.exists():
        data = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
        account_id = data.get("account_id")
        api_token = data.get("api_token")
        if account_id and api_token:
            return account_id, api_token

    raise RuntimeError(
        "No Cloudflare credentials found. Either set CF_ACCOUNT_ID and "
        "CF_API_TOKEN environment variables, or create "
        f"{CREDENTIALS_FILE} with {{\"account_id\": ..., \"api_token\": ...}}. "
        "See the setup instructions at the top of this file."
    )


def _fit_to_size(image_bytes: bytes, width: int, height: int) -> bytes:
    """
    flux-1-schnell always returns a fixed square image regardless of what
    we ask for, so we center-crop-and-resize ("cover" fit) to your target
    width/height ourselves -- this avoids the stretching/squishing you'd
    get from a naive resize, keeping characters' proportions correct.
    """
    img = Image.open(BytesIO(image_bytes)).convert("RGB")
    src_w, src_h = img.size
    target_ratio = width / height
    src_ratio = src_w / src_h

    if src_ratio > target_ratio:
        # Source is relatively wider than target -- crop the sides.
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    else:
        # Source is relatively taller than target -- crop top/bottom.
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))

    img = img.resize((width, height), Image.LANCZOS)
    out_buf = BytesIO()
    img.save(out_buf, format="PNG")
    return out_buf.getvalue()


def generate_image(prompt: str, out_path, width=1280, height=720, seed=None, retries=3):
    """
    Same signature as modules.image_generator.generate_image, so it's a
    drop-in swap. Calls Cloudflare Workers AI directly over HTTPS -- no
    local server or GPU needed.

    Note: `seed` is accepted for signature-compatibility with the rest of
    the pipeline (orchestrator_generate.py passes one for every scene) but
    is NOT sent to the API. Despite Cloudflare's own docs showing a "seed"
    field in their example curl, their actual schema currently rejects it
    ("Additional or unevaluated properties '/seed' not allowed") -- so
    passing it fails every single call. This means you can't get
    reproducible/deterministic renders from this backend for now; each
    call will produce a different image even with the same prompt.
    """
    account_id, api_token = _load_credentials()
    url = CF_API_BASE.format(account_id=account_id, model=MODEL)
    headers = {"Authorization": f"Bearer {api_token}"}

    # flux-1-schnell's only currently-accepted parameters are prompt and
    # steps (max 8). seed is intentionally NOT included -- see docstring.
    payload = {"prompt": prompt, "steps": 4}

    last_err = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=90)
            if not resp.ok:
                # Surface Cloudflare's actual error body -- this is what a
                # bare raise_for_status() was hiding before, making 400s
                # impossible to diagnose from the traceback alone.
                if resp.status_code in (401, 403):
                    raise RuntimeError(
                        f"HTTP {resp.status_code} -- check your Cloudflare API token has "
                        f"'Workers AI: Read' permission and the account ID is correct. "
                        f"Response: {resp.text[:500]}"
                    )
                if resp.status_code == 429 and "3036" in resp.text:
                    # Cloudflare's specific "out of free neurons for today"
                    # error (internal code 3036). At ~58 neurons/image this
                    # pipeline uses roughly 15-20 images/day out of the
                    # 10,000/day free allowance, so hitting this in normal
                    # use would mean something unusual happened (e.g. a lot
                    # of retried/re-run jobs in one day) -- not a bug to
                    # chase, just wait for the reset.
                    raise RuntimeError(
                        "Cloudflare's free daily image-generation quota (10,000 neurons) "
                        "is used up for today. It resets automatically at 00:00 UTC (5:30 AM "
                        "IST) -- no action needed, just try again after that, or wait for "
                        "tomorrow's scheduled run."
                    )
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:500]}")

            content_type = resp.headers.get("content-type", "")
            if "application/json" in content_type:
                # flux-1-schnell responds with JSON containing a base64 image.
                data = resp.json()
                if not data.get("success", True) and "errors" in data:
                    raise RuntimeError(f"Cloudflare API error: {data['errors']}")
                image_b64 = data["result"]["image"]
                image_bytes = base64.b64decode(image_b64)
            else:
                # Some models (e.g. plain SDXL) respond with raw image bytes.
                image_bytes = resp.content

            fitted_bytes = _fit_to_size(image_bytes, width, height)
            with open(out_path, "wb") as f:
                f.write(fitted_bytes)
            return out_path

        except RuntimeError:
            raise
        except Exception as e:  # noqa: BLE001
            last_err = e
            print(f"[image_generator_cloudflare] attempt {attempt} failed: {e}")
            time.sleep(5 * attempt)

    raise RuntimeError(f"Cloudflare Workers AI image generation failed after {retries} attempts: {last_err}")