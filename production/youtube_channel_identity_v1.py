import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKEN_FILE = ROOT / "secrets" / "youtube" / "token.json"
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

def main():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    if not TOKEN_FILE.is_file():
        raise FileNotFoundError("OAuth token not found. Run OAuth authentication first.")

    credentials = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if not credentials.valid:
        if not credentials.refresh_token:
            raise RuntimeError("Token expired and refresh token is unavailable.")
        credentials.refresh(Request())
        temp = TOKEN_FILE.with_suffix(".tmp")
        temp.write_text(credentials.to_json(), encoding="utf-8")
        os.replace(temp, TOKEN_FILE)

    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)

    response = youtube.channels().list(
        part="snippet,contentDetails",
        mine=True,
        maxResults=50
    ).execute()

    channels = []
    for item in response.get("items", []):
        snippet = item.get("snippet", {})
        playlists = item.get("contentDetails", {}).get("relatedPlaylists", {})
        channels.append({
            "channel_id": item.get("id"),
            "channel_name": snippet.get("title"),
            "handle_or_custom_url": snippet.get("customUrl"),
            "uploads_playlist_id": playlists.get("uploads"),
        })

    expected_name = "The Success Paradoxs"
    expected_handle = "@The_Success_Paradoxs"

    matches = [
        c for c in channels
        if (c.get("channel_name") or "").strip().casefold() == expected_name.casefold()
        or (c.get("handle_or_custom_url") or "").strip().casefold() == expected_handle.casefold()
    ]

    result = {
        "status": "CHANNEL_MATCH_FOUND" if matches else "CHANNEL_IDENTITY_REVIEW_REQUIRED",
        "expected_channel_name": expected_name,
        "expected_handle": expected_handle,
        "channels_found": len(channels),
        "matching_channels": matches,
        "authenticated_channels": channels,
        "upload_executed": False,
        "upload_authorized": False,
        "public_upload_authorized": False
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if matches else 3

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({
            "status": "CHANNEL_IDENTITY_CHECK_ERROR",
            "error": str(exc),
            "upload_executed": False,
            "upload_authorized": False
        }, indent=2))
        raise SystemExit(2)
