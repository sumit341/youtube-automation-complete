from __future__ import annotations

import hashlib
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else Path.cwd().resolve()
PIPELINE = ROOT / "production" / "phase2_pipeline_v1.py"
TEST = ROOT / "tests" / "test_phase2_generation_failure_status.py"

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def replace_once(text: str, pattern: str, replacement: str, label: str) -> tuple[str, str]:
    matches = list(re.finditer(pattern, text, flags=re.MULTILINE))
    if len(matches) == 1:
        return re.sub(pattern, replacement, text, count=1, flags=re.MULTILINE), "UPDATED"
    # Idempotent case: detect the desired new state.
    desired = list(re.finditer(re.escape(replacement), text, flags=re.MULTILINE))
    if len(desired) == 1:
        return text, "ALREADY_APPLIED"
    raise RuntimeError(f"{label}: expected exactly one old match, found {len(matches)}; desired-state matches={len(desired)}")

def main() -> int:
    for p in (PIPELINE, TEST):
        if not p.is_file():
            print("PATCH STOPPED — required file missing:", p)
            return 2

    pipeline = PIPELINE.read_text(encoding="utf-8-sig")
    test = TEST.read_text(encoding="utf-8-sig")
    original = {"pipeline": pipeline, "test": test}
    changes = []

    # Report capabilities truthfully: automatic worker invocation is not wired into this pipeline.
    pipeline, state = replace_once(
        pipeline,
        r'^(\s*)"automatic_script_regeneration"\s*:\s*True,',
        r'\1"automatic_script_regeneration": False,\n\1"bounded_generation_retries_within_authorized_request": True,',
        "pipeline capability declaration",
    )
    changes.append(("pipeline capability", state))

    # The generator's NEEDS_REGENERATION report means it exhausted its configured attempts;
    # keep the input report status as-is, but classify the pipeline outcome accurately.
    start = pipeline.find("def classify_generation_failure")
    end = pipeline.find("\ndef validate_topic_id", start)
    if start < 0 or end < 0:
        raise RuntimeError("Could not isolate classify_generation_failure()")
    block = pipeline[start:end]
    block, state = replace_once(
        block,
        r'"status":\s*"NEEDS_REGENERATION"',
        '"status": "GENERATION_RETRIES_EXHAUSTED"',
        "classified failure status",
    )
    pipeline = pipeline[:start] + block + pipeline[end:]
    changes.append(("classified failure status", state))

    pipeline, state = replace_once(
        pipeline,
        r'assert generation_failure\["status"\]\s*==\s*"NEEDS_REGENERATION"',
        'assert generation_failure["status"] == "GENERATION_RETRIES_EXHAUSTED"',
        "pipeline self-test expectation",
    )
    changes.append(("pipeline self-test", state))

    pipeline, state = replace_once(
        pipeline,
        r'report\["status"\]\s*=\s*"NEEDS_REGENERATION"',
        'report["status"] = "GENERATION_RETRIES_EXHAUSTED"',
        "pipeline final status",
    )
    changes.append(("pipeline final status", state))

    pipeline, state = replace_once(
        pipeline,
        r'"action":\s*"BOUNDED_GENERATION_ATTEMPTS_EXHAUSTED_REVIEW_BRIEF_AND_RETRY_LATER"',
        '"action": "GENERATION_RETRIES_EXHAUSTED_NO_AUTOMATIC_RETRY_SCHEDULED_REVIEW_BEFORE_A_NEW_EXPLICIT_RUN"',
        "failure queue action",
    )
    changes.append(("failure queue action", state))

    test, state = replace_once(
        test,
        r'assert result\["status"\]\s*==\s*"NEEDS_REGENERATION"',
        'assert result["status"] == "GENERATION_RETRIES_EXHAUSTED"',
        "regression test expectation",
    )
    changes.append(("regression test", state))

    # Update stale prose only if present; do not require it for safe application.
    old_line = "Gemini generates a new topic-specific draft from reviewed evidence; failed QA remains on HOLD."
    new_line = "Gemini generation retries are bounded within one explicitly authorized API run; the separate queue worker is not automatically invoked."
    if old_line in pipeline:
        pipeline = pipeline.replace(old_line, new_line, 1)
        changes.append(("pipeline limitation text", "UPDATED"))
    elif new_line in pipeline:
        changes.append(("pipeline limitation text", "ALREADY_APPLIED"))
    else:
        changes.append(("pipeline limitation text", "SKIPPED_NO_EXACT_PROSE_MATCH"))

    if pipeline == original["pipeline"] and test == original["test"]:
        print("No file changes required; requested truthful-status changes already appear applied.")
        return 0

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = ROOT / "backups" / f"phase2_truthful_status_patch_v2_{stamp}"
    backup.mkdir(parents=True, exist_ok=False)
    shutil.copy2(PIPELINE, backup / "phase2_pipeline_v1.py")
    shutil.copy2(TEST, backup / "test_phase2_generation_failure_status.py")

    try:
        PIPELINE.write_text(pipeline, encoding="utf-8", newline="\n")
        TEST.write_text(test, encoding="utf-8", newline="\n")
    except Exception:
        shutil.copy2(backup / "phase2_pipeline_v1.py", PIPELINE)
        shutil.copy2(backup / "test_phase2_generation_failure_status.py", TEST)
        raise

    print("PHASE 2 TRUTHFUL STATUS PATCH V2: APPLIED")
    print("Project:", ROOT)
    print("Backup:", backup)
    for label, state in changes:
        print(f"{label}: {state}")
    print("pipeline SHA256:", sha(PIPELINE))
    print("test SHA256:", sha(TEST))
    print("No research decisions, drafts, evidence, credentials, assets, API calls, rendering, or upload flags changed.")
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print("PATCH STOPPED —", exc)
        raise SystemExit(3)
