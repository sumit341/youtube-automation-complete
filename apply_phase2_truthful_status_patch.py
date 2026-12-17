from __future__ import annotations

import hashlib
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(sys.argv[1]).expanduser().resolve() if len(sys.argv) > 1 else Path.cwd().resolve()
FILES = {
    "pipeline": ROOT / "production" / "phase2_pipeline_v1.py",
    "test": ROOT / "tests" / "test_phase2_generation_failure_status.py",
}

REPLACEMENTS = {
    "pipeline": [
        (
            '            "automatic_script_regeneration": True,',
            '            "automatic_script_regeneration": False,\n'
            '            "bounded_generation_retries_within_authorized_request": True,',
        ),
        (
            '        "status": "NEEDS_REGENERATION",\n        "reason": str(failure_report.get("reason") or "LONG_SCRIPT_COMPLETENESS_RANGE_NOT_MET"),',
            '        "status": "GENERATION_RETRIES_EXHAUSTED",\n        "reason": str(failure_report.get("reason") or "LONG_SCRIPT_COMPLETENESS_RANGE_NOT_MET"),',
        ),
        (
            '            "Gemini generates a new topic-specific draft from reviewed evidence; failed QA remains on HOLD.",',
            '            "Gemini performs up to three completeness retries only inside one explicitly authorized API run; the separate queue worker is opt-in and is not automatically invoked.",',
        ),
        (
            '                    report["status"] = "NEEDS_REGENERATION"',
            '                    report["status"] = "GENERATION_RETRIES_EXHAUSTED"',
        ),
        (
            '                        "action": "BOUNDED_GENERATION_ATTEMPTS_EXHAUSTED_REVIEW_BRIEF_AND_RETRY_LATER",',
            '                        "action": "GENERATION_RETRIES_EXHAUSTED_NO_AUTOMATIC_RETRY_SCHEDULED_REVIEW_BEFORE_A_NEW_EXPLICIT_RUN",',
        ),
    ],
    "test": [
        ('    assert result["status"] == "NEEDS_REGENERATION"', '    assert result["status"] == "GENERATION_RETRIES_EXHAUSTED"'),
    ],
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    missing = [str(p) for p in FILES.values() if not p.is_file()]
    if missing:
        print("PATCH STOPPED — required files missing:")
        print("\n".join(missing))
        return 2

    originals = {key: path.read_text(encoding="utf-8-sig") for key, path in FILES.items()}
    updated = dict(originals)
    for key, pairs in REPLACEMENTS.items():
        for old, new in pairs:
            count = updated[key].count(old)
            if count != 1:
                print(f"PATCH STOPPED — expected one exact match in {FILES[key]} but found {count}.")
                return 3
            updated[key] = updated[key].replace(old, new, 1)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_root = ROOT / "backups" / f"phase2_truthful_status_patch_{stamp}"
    backup_root.mkdir(parents=True, exist_ok=False)
    for key, path in FILES.items():
        rel = path.relative_to(ROOT)
        target = backup_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)

    try:
        for key, path in FILES.items():
            path.write_text(updated[key], encoding="utf-8", newline="\n")
    except Exception:
        for key, path in FILES.items():
            shutil.copy2(backup_root / path.relative_to(ROOT), path)
        raise

    print("PHASE 2 TRUTHFUL STATUS PATCH: APPLIED")
    print("Project:", ROOT)
    print("Backup:", backup_root)
    for key, path in FILES.items():
        print(f"{path.relative_to(ROOT)} SHA256 {digest(path)}")
    print("\nNo research decision, draft, credentials, assets, render or upload flags were changed.")
    print("No Gemini/API request was made.")
    print("Run the regression suite with the project's .venv Python.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
