"""
Handles YouTube OAuth (one-time interactive login, then silent token
refresh forever) and video uploads via the Data API v3.

Setup required once (see README):
  1. Create a Google Cloud project, enable "YouTube Data API v3".
  2. Create OAuth 2.0 credentials (type: Desktop app), download the JSON,
     save it as youtube_client_secret.json in this project's root.
  3. Run `python -m modules.youtube_uploader` once to do the interactive
     browser login. This creates youtube_token.json, which is reused
     automatically after that -- no more human interaction needed for
     uploads (only re-auth is needed if you ever revoke access).

Quota note: YouTube's default daily upload quota comfortably covers a
handful of uploads/day (each upload costs ~1600 quota units against a
10,000/day default), which is exactly why this plan targets 1-3
videos/day rather than dozens.

Token expiry note: if your Google Cloud OAuth consent screen is still in
"Testing" publishing status (Google Cloud Console -> APIs & Services ->
OAuth consent screen), Google auto-revokes refresh tokens after 7 days --
that's the "invalid_grant: Token has been expired or revoked" error. Fix
it permanently by publishing the app (click "Publish App" there; it's fine
to stay "Testing" mode's user cap-free by choosing "External" + your own
account as a test user is what expires -- for a personal-use script,
easiest is: on the OAuth consent screen, set Publishing status to "In
production"). Until then, this file will auto-detect the expired token,
delete it, and re-run the interactive browser login for you.
"""
from pathlib import Path

import google.auth.transport.requests
from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from config import YOUTUBE_CLIENT_SECRET_FILE, YOUTUBE_TOKEN_FILE, YOUTUBE_SCOPES, CHANNEL_MADE_FOR_KIDS


def _run_interactive_login():
    if not YOUTUBE_CLIENT_SECRET_FILE.exists():
        raise RuntimeError(
            f"Missing {YOUTUBE_CLIENT_SECRET_FILE.name}. Download it from Google Cloud "
            "Console (OAuth client, Desktop app type) and place it in the project root."
        )
    flow = InstalledAppFlow.from_client_secrets_file(str(YOUTUBE_CLIENT_SECRET_FILE), YOUTUBE_SCOPES)
    creds = flow.run_local_server(port=0)
    YOUTUBE_TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return creds


def _get_credentials():
    creds = None
    if YOUTUBE_TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(YOUTUBE_TOKEN_FILE), YOUTUBE_SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(google.auth.transport.requests.Request())
                YOUTUBE_TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
            except RefreshError as e:
                # The saved refresh token itself is dead (expired/revoked) --
                # refreshing can't fix this, only a fresh interactive login can.
                # This previously crashed the upload with no recovery.
                print(f"[youtube_uploader] saved token is expired/revoked ({e}); "
                      "deleting it and starting a fresh browser login...")
                YOUTUBE_TOKEN_FILE.unlink(missing_ok=True)
                creds = _run_interactive_login()
        else:
            creds = _run_interactive_login()

    return creds


def get_youtube_client():
    creds = _get_credentials()
    return build("youtube", "v3", credentials=creds)


def upload_video(video_path: Path, thumbnail_path: Path, title: str, description: str,
                  tags: list, category_id: str = "22", privacy_status: str = "public",
                  upload_thumbnail: bool = True):
    youtube = get_youtube_client()

    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": tags[:15],
            "categoryId": category_id,  # 22 = People & Blogs; consider 27 = Education
        },
        "status": {
            "privacyStatus": privacy_status,
            # Required, accurate flag for children's content. This also
            # disables comments/personalized ads per YouTube's COPPA rules --
            # do not set this to False for a channel aimed at kids.
            "selfDeclaredMadeForKids": CHANNEL_MADE_FOR_KIDS,
        },
    }

    media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"Upload progress: {int(status.progress() * 100)}%")

    video_id = response["id"]

    if upload_thumbnail and thumbnail_path and Path(thumbnail_path).exists():
        try:
            youtube.thumbnails().set(
                videoId=video_id, media_body=MediaFileUpload(str(thumbnail_path))
            ).execute()
        except Exception as e:  # noqa: BLE001
            # The video itself is already live at this point -- a thumbnail failure
            # (e.g. channel not phone-verified, which YouTube requires for custom
            # thumbnails) shouldn't be treated as if the whole upload failed.
            print(f"Video {video_id} uploaded, but setting the thumbnail failed: {e}")
            print("Common cause: your channel needs phone verification -- see https://youtube.com/verify")
    elif not upload_thumbnail:
        print(f"Video {video_id}: skipping thumbnail API call (quota protection for Shorts).")

    return video_id


if __name__ == "__main__":
    # Run this file directly once to do the interactive OAuth login.
    get_youtube_client()
    print("YouTube auth successful. youtube_token.json saved -- future uploads run unattended.")