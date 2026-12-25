from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

MAX_FILES = 500
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".wma"}
PATTERNS = (
    "production/runs/**/*voice*",
    "production/runs/**/*audio*",
    "reports/voice_smoke_tests/**/*",
)

def _scan(root: Path) -> list[Path]:
    found = {}
    for pattern in PATTERNS:
        try:
            for path in root.glob(pattern):
                if path.is_file():
                    found[str(path.resolve())] = path
        except OSError:
            continue
    return sorted(
        found.values(),
        key=lambda p: p.stat().st_mtime_ns,
        reverse=True
    )[:MAX_FILES]

def _relative(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return "OUTSIDE_PROJECT_ROOT"

def _run_id(path: Path, root: Path) -> str:
    try:
        parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        return "UNKNOWN"
    for i, part in enumerate(parts[:-1]):
        if part.lower() == "runs":
            return parts[i + 1]
    return "UNLINKED"

def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None

def _status(data: Any) -> str:
    if isinstance(data, dict):
        for key in ("status", "overall_status", "result", "stage_status"):
            value = data.get(key)
            if isinstance(value, (str, int, float, bool)) and str(value).strip():
                return str(value)
    return "UNKNOWN"

def build_voiceover_status(root: Path | str) -> dict[str, Any]:
    root = Path(root).resolve()
    paths = _scan(root)
    audio = []
    reports = []

    for path in paths:
        try:
            stat = path.stat()
        except OSError:
            continue

        run_id = _run_id(path, root)
        record = {
            "file": _relative(path, root),
            "name": path.name,
            "run_id": run_id,
            "size_bytes": stat.st_size,
            "modified": stat.st_mtime,
        }

        if path.suffix.lower() in AUDIO_EXTENSIONS:
            audio.append(record)
        elif path.suffix.lower() == ".json":
            data = _read_json(path)
            reports.append({
                **record,
                "readability": "READABLE" if data is not None else "UNREADABLE",
                "status": _status(data),
            })

    report_map = {}
    for report in reports:
        if report["run_id"] not in ("UNKNOWN", "UNLINKED"):
            report_map.setdefault(report["run_id"], []).append(report)

    for item in audio:
        linked = report_map.get(item["run_id"], [])
        item["linked_reports"] = [x["file"] for x in linked]
        item["report_count"] = len(linked)
        item["evidence_status"] = "FOUND" if linked else "NOT_LINKED"

        # Multiple reports for one run are ambiguous; do not select one arbitrarily.
        statuses = {x["status"] for x in linked}
        item["voice_stage_status"] = (
            next(iter(statuses))
            if len(linked) == 1
            else "AMBIGUOUS" if len(linked) > 1
            else "UNKNOWN"
        )

    return {
        "mode": "READ_ONLY",
        "audio_count": len(audio),
        "report_count": len(reports),
        "audio_with_reports": sum(x["report_count"] > 0 for x in audio),
        "audio_without_reports": sum(x["report_count"] == 0 for x in audio),
        "audio": audio,
        "reports": reports,
        "voice_stage_counts": dict(sorted(Counter(
            x["voice_stage_status"] for x in audio
        ).items())),
        "report_status_counts": dict(sorted(Counter(
            x["status"] for x in reports
        ).items())),
        "audio_extensions": dict(sorted(Counter(
            Path(x["file"]).suffix.lower() for x in audio
        ).items())),
        "policy": (
            "Read-only discovery. Audio presence does not prove successful "
            "generation or quality. Reports link only by matching run ID. "
            "Multiple reports for a run are marked AMBIGUOUS. Missing evidence "
            "remains UNKNOWN."
        ),
    }
