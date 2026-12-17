from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import datetime
from pathlib import Path

VERSION = "1.0.0"
MAX_TITLE = 100
MAX_DESCRIPTION = 5000
MAX_TAGS_LENGTH = 500
MAX_THUMBNAIL_BYTES = 2 * 1024 * 1024

TEMPLATE = {
    "metadata_version": "1.0",
    "channel": {
        "name": "The Success Paradoxs",
        "url": "https://www.youtube.com/@The_Success_Paradoxs"
    },
    "items": [
        {
            "id": "long_video",
            "title": "ADD LONG VIDEO TITLE",
            "description": "ADD LONG VIDEO DESCRIPTION",
            "tags": ["psychology", "money", "success"],
            "video_path": "ADD_LONG_VIDEO_PATH",
            "thumbnail_path": "ADD_LONG_THUMBNAIL_PATH",
            "privacy_status": "private",
            "category_id": "27",
            "default_language": "hi",
            "publish_at": None
        },
        {
            "id": "short_video",
            "title": "ADD SHORT VIDEO TITLE",
            "description": "ADD SHORT VIDEO DESCRIPTION",
            "tags": ["psychology", "money", "shorts"],
            "video_path": "ADD_SHORT_VIDEO_PATH",
            "thumbnail_path": "ADD_SHORT_THUMBNAIL_PATH",
            "privacy_status": "private",
            "category_id": "27",
            "default_language": "hi",
            "publish_at": None
        }
    ]
}

def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def probe_image(path):
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height", "-of", "json", str(path)],
        capture_output=True, text=True, encoding="utf-8",
        errors="replace"
    )
    if p.returncode:
        raise ValueError("Thumbnail image cannot be decoded by FFprobe")
    data = json.loads(p.stdout)
    streams = [x for x in data.get("streams", [])
               if x.get("codec_type") == "video"]
    if not streams:
        raise ValueError("No image/video stream found in thumbnail")
    return streams[0]

def main():
    ap = argparse.ArgumentParser(description="Local YouTube publishing packager")
    ap.add_argument("--metadata", default="config/youtube_publish_metadata.json")
    ap.add_argument("--output-dir", default="publishing/packages")
    ap.add_argument("--init", action="store_true")
    ap.add_argument("--allow-repackage", action="store_true")
    args = ap.parse_args()

    metadata_path = Path(args.metadata).resolve()
    if args.init:
        metadata_path.parent.mkdir(parents=True, exist_ok=True)
        if metadata_path.exists():
            raise FileExistsError(
                f"Metadata already exists; preserving it: {metadata_path}"
            )
        metadata_path.write_text(
            json.dumps(TEMPLATE, indent=2), encoding="utf-8"
        )
        print(json.dumps({
            "status": "METADATA_TEMPLATE_CREATED",
            "path": str(metadata_path)
        }, indent=2))
        return 0

    if not metadata_path.is_file():
        raise FileNotFoundError(
            f"Metadata file missing. First run with --init: {metadata_path}"
        )

    metadata = json.loads(metadata_path.read_text(encoding="utf-8-sig"))
    items = metadata.get("items", [])
    errors = []
    prepared = []
    seen_ids = set()
    seen_hashes = set()

    if len(items) != 2:
        errors.append("Exactly two items are required: long_video and short_video.")

    if not metadata.get("channel", {}).get("name"):
        errors.append("Channel name is missing.")

    for item in items:
        item_id = item.get("id", "unknown")
        if item_id in seen_ids:
            errors.append(f"{item_id}: duplicate item ID.")
        seen_ids.add(item_id)

        if item_id not in ("long_video", "short_video"):
            errors.append(f"{item_id}: unsupported item ID.")

        title = item.get("title", "").strip()
        description = item.get("description", "").strip()
        tags = item.get("tags", [])
        privacy = item.get("privacy_status", "private")

        if not title or title.startswith("ADD "):
            errors.append(f"{item_id}: title is not finalized.")
        elif len(title) > MAX_TITLE:
            errors.append(f"{item_id}: title exceeds 100 characters.")

        if not description or description.startswith("ADD "):
            errors.append(f"{item_id}: description is not finalized.")
        elif len(description) > MAX_DESCRIPTION:
            errors.append(f"{item_id}: description exceeds 5000 characters.")

        if not isinstance(tags, list) or not all(
            isinstance(x, str) and x.strip() for x in tags
        ):
            errors.append(f"{item_id}: tags must be a list of non-empty strings.")
            tags = []
        elif len(",".join(tags)) > MAX_TAGS_LENGTH:
            errors.append(f"{item_id}: combined tags exceed 500 characters.")

        if privacy not in ("private", "unlisted"):
            errors.append(
                f"{item_id}: only private/unlisted metadata allowed at this stage."
            )

        if not str(item.get("category_id", "")).isdigit():
            errors.append(f"{item_id}: valid numeric category_id required.")

        if not item.get("default_language"):
            errors.append(f"{item_id}: default_language is missing.")

        video = Path(item.get("video_path", ""))
        thumbnail = Path(item.get("thumbnail_path", ""))
        if not video.is_absolute():
            video = (metadata_path.parent / video).resolve()
        if not thumbnail.is_absolute():
            thumbnail = (metadata_path.parent / thumbnail).resolve()

        if not video.is_file():
            errors.append(f"{item_id}: video file not found: {video}")
            continue
        if video.stat().st_size <= 100_000:
            errors.append(f"{item_id}: video file is unexpectedly small.")

        if not thumbnail.is_file():
            errors.append(f"{item_id}: thumbnail not found: {thumbnail}")
            continue

        if thumbnail.stat().st_size > MAX_THUMBNAIL_BYTES:
            errors.append(f"{item_id}: thumbnail exceeds 2 MB.")

        try:
            image = probe_image(thumbnail)
        except Exception as exc:
            errors.append(f"{item_id}: thumbnail validation failed: {exc}")
            continue

        video_hash = sha256(video)
        thumbnail_hash = sha256(thumbnail)

        if video_hash in seen_hashes:
            errors.append(f"{item_id}: same video file used more than once.")
        seen_hashes.add(video_hash)

        prepared.append({
            "id": item_id,
            "title": title,
            "description": description,
            "tags": tags,
            "privacy_status": privacy,
            "category_id": item["category_id"],
            "default_language": item["default_language"],
            "publish_at": item.get("publish_at"),
            "video": {
                "path": str(video),
                "size_bytes": video.stat().st_size,
                "sha256": video_hash
            },
            "thumbnail": {
                "path": str(thumbnail),
                "size_bytes": thumbnail.stat().st_size,
                "sha256": thumbnail_hash,
                "width": image.get("width"),
                "height": image.get("height")
            }
        })

    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = Path.cwd() / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    registry_path = output_dir / "package_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8")) \
        if registry_path.is_file() else {"version": VERSION, "packages": []}

    known_hashes = {
        asset.get("video_sha256")
        for package in registry.get("packages", [])
        for asset in package.get("assets", [])
    }

    if not args.allow_repackage:
        for item in prepared:
            if item["video"]["sha256"] in known_hashes:
                errors.append(
                    f"{item['id']}: video hash already exists in package registry."
                )

    if errors:
        print(json.dumps({
            "status": "PACKAGE_REJECTED",
            "errors": errors
        }, indent=2))
        return 2

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    package_id = f"youtube_package_{stamp}"

    package = {
        "version": VERSION,
        "package_id": package_id,
        "created_at": datetime.now().astimezone().isoformat(),
        "channel": metadata["channel"],
        "items": prepared,
        "package_status": "READY_FOR_UPLOAD_AUTHORIZATION",
        "upload_authorized": False,
        "public_upload_authorized": False,
        "api_upload_executed": False
    }

    package_path = output_dir / f"{package_id}.json"
    package_path.write_text(json.dumps(package, indent=2), encoding="utf-8")

    registry.setdefault("packages", []).append({
        "package_id": package_id,
        "created_at": package["created_at"],
        "status": "PACKAGE_READY_NOT_UPLOADED",
        "assets": [
            {
                "item_id": x["id"],
                "video_sha256": x["video"]["sha256"]
            } for x in prepared
        ]
    })
    registry_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")

    print(json.dumps({
        "status": "PUBLISH_PACKAGE_READY",
        "package": str(package_path),
        "registry": str(registry_path),
        "items": [x["id"] for x in prepared],
        "upload_authorized": False,
        "api_upload_executed": False
    }, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
