from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "production" / "runs" / "E1irX9cDX8U" / "script_regeneration_queue_v1.json"


def load_queue(path: Path):
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, list):
        raise ValueError("Regeneration queue must be a JSON list.")
    return data


def save_queue(path: Path, queue):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(queue, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


def main():
    parser = argparse.ArgumentParser(
        description="Bounded, opt-in worker for queued script regeneration."
    )
    parser.add_argument("--topic-id", default="E1irX9cDX8U")
    parser.add_argument("--queue", type=Path, default=None)
    parser.add_argument("--execute", action="store_true",
                        help="Explicitly authorize Gemini regeneration requests.")
    args = parser.parse_args()

    from research_approval_guard_v1 import require_research_approval
    approval = require_research_approval(args.topic_id)
    queue_path = args.queue or (ROOT / "production" / "runs" / args.topic_id / "script_regeneration_queue_v1.json")

    queue = load_queue(queue_path)
    eligible = [
        item for item in queue
        if item.get("video_id") == args.topic_id
        and item.get("status") in ("QUEUED_NOT_EXECUTED", "RETRY_PENDING")
        and int(item.get("attempts", 0)) < int(item.get("max_attempts", 2))
    ][:1]

    print("TOPIC:", args.topic_id)
    print("RESEARCH DECISION:", approval["research_decision"])
    print("ELIGIBLE QUEUE ITEMS:", len(eligible))
    if not args.execute:
        print("MODE: DRY RUN — no Gemini request was made.")
        print("Use --execute only when you explicitly authorize API generation.")
        return 0

    if not eligible:
        print("No eligible regeneration items.")
        return 0

    generator = ROOT / "production" / "gemini_draft_generator_v1.py"
    for item in eligible:
        item["attempts"] = int(item.get("attempts", 0)) + 1
        item["last_attempt_at"] = datetime.now(timezone.utc).isoformat()
        item["status"] = "RUNNING"
        save_queue(queue_path, queue)

        result = subprocess.run(
            [sys.executable, str(generator), "--topic-id", args.topic_id, "--execute-gemini"],
            cwd=ROOT,
            check=False,
        )
        item["last_exit_code"] = result.returncode
        item["status"] = "REGENERATED_DRAFT_CREATED" if result.returncode == 0 else (
            "RETRY_PENDING" if item["attempts"] < int(item.get("max_attempts", 2))
            else "EXHAUSTED"
        )
        item["finished_at"] = datetime.now(timezone.utc).isoformat()
        save_queue(queue_path, queue)

        if result.returncode != 0:
            print("Regeneration failed; queue item remains bounded.")
            return result.returncode

    print("Regeneration worker completed.")
    print("Note: regenerated drafts still require fact-check, QA, visual and originality gates.")
    print("Production/render/upload approvals remain false.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
