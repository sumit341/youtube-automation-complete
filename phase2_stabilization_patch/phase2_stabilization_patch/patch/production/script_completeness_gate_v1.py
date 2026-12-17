from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOPIC_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
TOKEN_RE = re.compile(r"\b[\w’'-]+\b")


def extract_narration(text: str) -> str:
    """Extract spoken text only; exclude headings, metadata, mappings and notes."""
    sections = []
    current_heading = None
    current_lines = []
    has_headings = any(line.startswith("## ") for line in text.splitlines())

    if not has_headings:
        lines = []
        for line in text.splitlines():
            value = line.strip()
            if not value or value.startswith("#"):
                continue
            if value.lower().startswith(("topic:", "language:", "status:", "claim mapping:", "- ")):
                continue
            lines.append(value)
        return "\n".join(lines)

    for line in text.splitlines():
        if line.startswith("## "):
            if current_heading and current_heading.upper() not in {"DRAFT NOTES", "CLAIM MAPPING"}:
                sections.extend(current_lines)
            current_heading = line[3:].strip()
            current_lines = []
            continue
        value = line.strip()
        if not current_heading:
            continue
        if value.lower().startswith("claim mapping:") or value.startswith("- "):
            continue
        if value:
            current_lines.append(value)

    if current_heading and current_heading.upper() not in {"DRAFT NOTES", "CLAIM MAPPING"}:
        sections.extend(current_lines)
    return "\n".join(sections)


def count_narration(text: str) -> int:
    return len(TOKEN_RE.findall(extract_narration(text)))


def safe_script_path(draft_dir: Path, filename: str) -> Path:
    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("Manifest script filename is missing.")
    path = (draft_dir / filename).resolve()
    try:
        path.relative_to(draft_dir.resolve())
    except ValueError as exc:
        raise ValueError("Manifest script path escapes the draft directory.") from exc
    return path


def run_gate(
    topic_id: str,
    minimum: int = 900,
    maximum: int = 1200,
    short_minimum: int = 85,
    short_maximum: int = 110,
) -> int:
    if not isinstance(topic_id, str) or not TOPIC_ID_RE.fullmatch(topic_id):
        raise ValueError("Invalid topic ID.")
    if minimum < 1 or maximum < minimum:
        raise ValueError("Invalid long-form word-count range.")
    if short_minimum < 1 or short_maximum < short_minimum:
        raise ValueError("Invalid Shorts word-count range.")

    run_dir = (ROOT / "production" / "runs" / topic_id).resolve()
    drafts_dir = run_dir / "drafts"
    manifests = list(drafts_dir.glob("*/draft_manifest.json"))
    if not manifests:
        raise FileNotFoundError(f"No draft manifest found for {topic_id}")

    manifest_path = max(manifests, key=lambda p: p.stat().st_mtime)
    draft_dir = manifest_path.parent.resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))

    long_path = safe_script_path(draft_dir, (manifest.get("long_script") or {}).get("file"))
    short_path = safe_script_path(draft_dir, (manifest.get("short_script") or {}).get("file"))
    if not long_path.is_file():
        raise FileNotFoundError(f"Long script not found: {long_path}")
    if not short_path.is_file():
        raise FileNotFoundError(f"Short script not found: {short_path}")

    long_words = count_narration(long_path.read_text(encoding="utf-8-sig"))
    short_words = count_narration(short_path.read_text(encoding="utf-8-sig"))
    long_pass = minimum <= long_words <= maximum
    short_pass = short_minimum <= short_words <= short_maximum
    passed = long_pass and short_pass

    failures = []
    if not long_pass:
        failures.append(f"LONG_SCRIPT_WORD_COUNT_{long_words}_OUTSIDE_{minimum}_{maximum}")
    if not short_pass:
        failures.append(f"SHORT_SCRIPT_WORD_COUNT_{short_words}_OUTSIDE_{short_minimum}_{short_maximum}")

    report = {
        "gate_version": "1.1",
        "video_id": topic_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "draft_directory": str(draft_dir),
        "long_script_file": str(long_path),
        "word_count": long_words,
        "minimum_words": minimum,
        "maximum_words": maximum,
        "long_status": "PASS" if long_pass else "NEEDS_REGENERATION",
        "short_script_file": str(short_path),
        "short_word_count": short_words,
        "short_minimum_words": short_minimum,
        "short_maximum_words": short_maximum,
        "short_status": "PASS" if short_pass else "NEEDS_REGENERATION",
        "status": "PASS" if passed else "NEEDS_REGENERATION",
        "regeneration": {
            "required": not passed,
            "status": "NOT_QUEUED" if passed else "QUEUED_NOT_EXECUTED",
            "reason": ";".join(failures),
            "attempts": 0,
            "max_attempts": 2,
        },
        "safety": {
            "original_draft_modified": False,
            "research_decision_modified": False,
            "production_approved": False,
            "render_authorized": False,
            "upload_authorized": False,
            "public_upload_authorized": False,
        },
    }

    report_path = draft_dir / "script_completeness_gate_v1_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    queue_path = run_dir / "script_regeneration_queue_v1.json"
    queue = []
    if queue_path.exists():
        loaded = json.loads(queue_path.read_text(encoding="utf-8-sig"))
        if not isinstance(loaded, list):
            raise ValueError("Regeneration queue must be a JSON list.")
        queue = loaded
    queue = [item for item in queue if item.get("draft_directory") != str(draft_dir)]
    if not passed:
        queue.append({
            "video_id": topic_id,
            "draft_directory": str(draft_dir),
            "reason": report["regeneration"]["reason"],
            "status": "QUEUED_NOT_EXECUTED",
            "attempts": 0,
            "max_attempts": 2,
        })
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    queue_path.write_text(json.dumps(queue, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 58)
    print("SCRIPT COMPLETENESS GATE v1.1")
    print("Video:", topic_id)
    print(f"Long narration: {long_words} words (required {minimum}-{maximum})")
    print(f"Short narration: {short_words} words (required {short_minimum}-{short_maximum})")
    print("Status:", report["status"])
    print("Report:", report_path)
    print("Production/render/upload authorization: False")
    return 0 if passed else 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--topic-id", required=True)
    parser.add_argument("--min-words", type=int, default=900)
    parser.add_argument("--max-words", type=int, default=1200)
    parser.add_argument("--min-short-words", type=int, default=85)
    parser.add_argument("--max-short-words", type=int, default=110)
    args = parser.parse_args()
    raise SystemExit(run_gate(
        args.topic_id, args.min_words, args.max_words,
        args.min_short_words, args.max_short_words,
    ))
