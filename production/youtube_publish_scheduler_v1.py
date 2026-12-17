from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

VERSION = "1.0.0"

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))

def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")

def parse_publish_time(value, item_id):
    if value is None:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        raise ValueError(f"{item_id}: publish_at must be ISO-8601.")
    if dt.tzinfo is None:
        raise ValueError(f"{item_id}: publish_at must include timezone.")
    if dt <= datetime.now(timezone.utc):
        raise ValueError(f"{item_id}: publish_at must be in the future.")
    return dt.astimezone(timezone.utc).isoformat()

def main():
    ap = argparse.ArgumentParser(description="Local publishing scheduler and upload ledger")
    ap.add_argument("--package", required=False)
    ap.add_argument("--ledger", default="publishing/upload_ledger.json")
    ap.add_argument("--commit", action="store_true",
                    help="Persist local schedule entries. Does not upload.")
    ap.add_argument("--init", action="store_true",
                    help="Create an empty ledger if it does not exist.")
    args = ap.parse_args()

    ledger_path = Path(args.ledger).resolve()
    if args.init:
        if ledger_path.exists():
            raise FileExistsError(f"Ledger already exists; preserving it: {ledger_path}")
        write_json(ledger_path, {
            "version": VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "entries": []
        })
        print(json.dumps({
            "status": "UPLOAD_LEDGER_INITIALIZED",
            "ledger": str(ledger_path)
        }, indent=2))
        return 0

    if not args.package:
        raise ValueError("--package is required unless --init is used.")

    package_path = Path(args.package).resolve()
    if not package_path.is_file():
        raise FileNotFoundError(package_path)

    package = read_json(package_path)
    if package.get("package_status") != "READY_FOR_UPLOAD_AUTHORIZATION":
        raise ValueError("Package is not in READY_FOR_UPLOAD_AUTHORIZATION state.")

    if package.get("upload_authorized") is True or package.get("api_upload_executed") is True:
        raise ValueError("This local scheduler refuses packages already marked uploaded/authorized.")

    items = package.get("items", [])
    if not items:
        raise ValueError("Package contains no publishing items.")

    if ledger_path.exists():
        ledger = read_json(ledger_path)
    else:
        ledger = {"version": VERSION, "entries": []}

    entries = ledger.setdefault("entries", [])
    existing_hashes = {
        entry.get("video_sha256") for entry in entries
        if entry.get("video_sha256")
    }
    existing_item_keys = {
        (entry.get("package_id"), entry.get("item_id")) for entry in entries
    }

    pending = []
    errors = []
    seen_hashes = set()
    package_id = package.get("package_id", package_path.stem)

    for item in items:
        item_id = item.get("id", "unknown")
        video = item.get("video", {})
        digest = video.get("sha256")
        video_path = Path(video.get("path", ""))

        if not digest or not video_path.is_file():
            errors.append(f"{item_id}: video or SHA-256 missing.")
            continue

        actual_hash = hashlib.sha256(video_path.read_bytes()).hexdigest()
        if actual_hash != digest:
            errors.append(f"{item_id}: video SHA-256 mismatch.")
            continue

        if digest in existing_hashes or digest in seen_hashes:
            errors.append(f"{item_id}: duplicate video already exists in ledger/package.")
            continue
        seen_hashes.add(digest)

        key = (package_id, item_id)
        if key in existing_item_keys:
            errors.append(f"{item_id}: package item already exists in ledger.")
            continue

        privacy = item.get("privacy_status", "private")
        if privacy not in ("private", "unlisted"):
            errors.append(f"{item_id}: public publishing is not permitted.")
            continue

        try:
            publish_at = parse_publish_time(item.get("publish_at"), item_id)
        except ValueError as exc:
            errors.append(str(exc))
            continue

        pending.append({
            "package_id": package_id,
            "item_id": item_id,
            "title": item.get("title"),
            "video_sha256": digest,
            "publish_at_utc": publish_at,
            "privacy_status": privacy,
            "status": "PENDING_UPLOAD_NOT_AUTHORIZED",
            "upload_authorized": False,
            "api_upload_executed": False,
            "created_at": datetime.now(timezone.utc).isoformat()
        })

    if errors:
        print(json.dumps({
            "status": "SCHEDULE_REJECTED",
            "errors": errors,
            "ledger_unchanged": True
        }, indent=2))
        return 2

    if args.commit:
        entries.extend(pending)
        write_json(ledger_path, ledger)
        status = "LOCAL_SCHEDULE_COMMITTED"
    else:
        status = "SCHEDULE_PREVIEW_ONLY"

    print(json.dumps({
        "status": status,
        "package_id": package_id,
        "planned_items": pending,
        "ledger": str(ledger_path),
        "ledger_written": bool(args.commit),
        "upload_authorized": False,
        "api_upload_executed": False,
        "public_upload_authorized": False
    }, indent=2))
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({
            "status": "SCHEDULER_ERROR",
            "error": str(exc),
            "upload_authorized": False
        }, indent=2))
        raise SystemExit(3)

