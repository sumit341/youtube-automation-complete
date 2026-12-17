from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET_DIR = ROOT / "secrets" / "youtube"
CLIENT_FILE = SECRET_DIR / "client_secret.json"
TOKEN_FILE = SECRET_DIR / "token.json"

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

def emit(data, code=0):
    print(json.dumps(data, indent=2, ensure_ascii=False))
    return code

def validate_client_file(path: Path):
    if not path.is_file():
        raise FileNotFoundError(
            f"OAuth client file missing: {path}. "
            "Download a Desktop app OAuth JSON from Google Cloud Console."
        )

    data = json.loads(path.read_text(encoding="utf-8"))
    if "installed" not in data:
        raise ValueError(
            "OAuth JSON must be a Desktop app client file with an 'installed' section."
        )

    required = ("client_id", "client_secret", "auth_uri", "token_uri")
    missing = [key for key in required if not data["installed"].get(key)]
    if missing:
        raise ValueError(f"OAuth client JSON missing fields: {missing}")

def load_credentials():
    from google.oauth2.credentials import Credentials

    if not TOKEN_FILE.is_file():
        raise FileNotFoundError("No OAuth token found. Run with --auth first.")

    info = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    return Credentials.from_authorized_user_info(info, SCOPES)

def save_credentials(credentials):
    SECRET_DIR.mkdir(parents=True, exist_ok=True)
    temp = TOKEN_FILE.with_suffix(".tmp")
    temp.write_text(credentials.to_json(), encoding="utf-8")
    os.replace(temp, TOKEN_FILE)

def authenticate():
    from google_auth_oauthlib.flow import InstalledAppFlow

    validate_client_file(CLIENT_FILE)
    SECRET_DIR.mkdir(parents=True, exist_ok=True)

    flow = InstalledAppFlow.from_client_secrets_file(
        str(CLIENT_FILE),
        scopes=SCOPES
    )

    credentials = flow.run_local_server(
        host="127.0.0.1",
        port=0,
        open_browser=True,
        access_type="offline",
        prompt="consent"
    )

    if not credentials or not credentials.valid:
        raise RuntimeError("Google OAuth did not return valid credentials.")

    save_credentials(credentials)

    return emit({
        "status": "OAUTH_AUTHENTICATION_SUCCESS",
        "token_file": str(TOKEN_FILE),
        "scopes": SCOPES,
        "token_saved": True,
        "video_upload_executed": False,
        "upload_authorized": False,
        "public_upload_authorized": False
    })

def status():
    if not TOKEN_FILE.is_file():
        return emit({
            "status": "OAUTH_NOT_CONFIGURED",
            "token_exists": False,
            "upload_executed": False
        })

    credentials = load_credentials()

    expiry = credentials.expiry.isoformat() if credentials.expiry else None

    return emit({
        "status": "TOKEN_VALID" if credentials.valid else (
            "TOKEN_EXPIRED_REFRESHABLE"
            if credentials.refresh_token else "TOKEN_INVALID"
        ),
        "token_exists": True,
        "valid": bool(credentials.valid),
        "expired": bool(credentials.expired),
        "has_refresh_token": bool(credentials.refresh_token),
        "expiry": expiry,
        "scopes": credentials.scopes,
        "upload_executed": False
    })

def refresh():
    from google.auth.transport.requests import Request

    credentials = load_credentials()

    if credentials.valid:
        return emit({
            "status": "TOKEN_ALREADY_VALID",
            "token_refreshed": False,
            "upload_executed": False
        })

    if not credentials.refresh_token:
        raise RuntimeError("Refresh token missing. Run --auth again.")

    credentials.refresh(Request())

    if not credentials.valid:
        raise RuntimeError("Token refresh did not produce valid credentials.")

    save_credentials(credentials)

    return emit({
        "status": "TOKEN_REFRESH_SUCCESS",
        "token_refreshed": True,
        "upload_executed": False
    })

def main():
    parser = argparse.ArgumentParser(
        description="Local YouTube OAuth manager. Does not upload videos."
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--self-test", action="store_true")
    group.add_argument("--auth", action="store_true")
    group.add_argument("--status", action="store_true")
    group.add_argument("--refresh", action="store_true")

    args = parser.parse_args()

    if args.self_test:
        from googleapiclient.discovery import build
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.oauth2.credentials import Credentials

        return emit({
            "status": "OAUTH_MODULE_SELF_TEST_PASS",
            "google_api_client": True,
            "oauth_flow": True,
            "credentials_module": True,
            "credential_directory": str(SECRET_DIR),
            "client_file_expected": str(CLIENT_FILE),
            "token_file_expected": str(TOKEN_FILE),
            "upload_executed": False
        })

    if args.auth:
        return authenticate()

    if args.status:
        return status()

    if args.refresh:
        return refresh()

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        emit({
            "status": "OAUTH_MANAGER_ERROR",
            "error": str(exc),
            "upload_executed": False,
            "upload_authorized": False
        }, 2)
        raise SystemExit(2)
