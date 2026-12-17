from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

def run_json(command):
    result = subprocess.run(
        command, capture_output=True, text=True,
        encoding="utf-8", errors="replace"
    )
    try:
        data = json.loads(result.stdout)
    except Exception:
        raise RuntimeError(
            "Subprocess did not return valid JSON.\n"
            + result.stdout[-2000:] + "\n" + result.stderr[-2000:]
        )
    return result.returncode, data

def main():
    ap = argparse.ArgumentParser(description="Master render QA workflow")
    ap.add_argument("--long-video", required=True)
    ap.add_argument("--short-video", required=True)
    ap.add_argument("--long-captions")
    ap.add_argument("--short-captions")
    ap.add_argument("--long-duration", type=float)
    ap.add_argument("--short-duration", type=float)
    ap.add_argument("--report-dir", default="reports/render_qa_gate_v1")
    args = ap.parse_args()

    root = Path.cwd()
    production = root / "production"
    batch_script = production / "render_qa_batch_v1.py"
    planner_script = production / "render_qa_failure_planner_v1.py"

    for script in (batch_script, planner_script):
        if not script.is_file():
            raise FileNotFoundError(f"Required module missing: {script}")

    report_dir = Path(args.report_dir)
    if not report_dir.is_absolute():
        report_dir = root / report_dir
    report_dir.mkdir(parents=True, exist_ok=True)

    batch_command = [
        sys.executable, str(batch_script),
        "--long-video", args.long_video,
        "--short-video", args.short_video,
        "--report-dir", str(report_dir)
    ]

    if args.long_captions:
        batch_command += ["--long-captions", args.long_captions]
    if args.short_captions:
        batch_command += ["--short-captions", args.short_captions]
    if args.long_duration is not None:
        batch_command += ["--long-duration", str(args.long_duration)]
    if args.short_duration is not None:
        batch_command += ["--short-duration", str(args.short_duration)]

    batch_code, batch = run_json(batch_command)
    combined_report = batch.get("combined_report")
    if not combined_report or not Path(combined_report).is_file():
        raise RuntimeError("Batch QA did not produce a combined report.")

    planner_command = [
        sys.executable, str(planner_script),
        "--input", str(combined_report),
        "--output-dir", str(report_dir)
    ]
    planner_code, planner = run_json(planner_command)

    passed = batch.get("status") == "BATCH_RENDER_QA_PASS"
    final = {
        "version": "1.0.0",
        "created_at": datetime.now().astimezone().isoformat(),
        "status": "MASTER_QA_PASS" if passed else "MASTER_QA_REPAIR_REQUIRED",
        "batch_qa_status": batch.get("status"),
        "repair_plan_status": planner.get("status"),
        "long_video_status": batch.get("long_video"),
        "short_video_status": batch.get("short_video"),
        "combined_qa_report": combined_report,
        "repair_plan_report": planner.get("report"),
        "repair_components": planner.get("repair_components", []),
        "automatic_repair_executed": False,
        "production_authorized": False,
        "render_authorized": False,
        "upload_authorized": False,
        "batch_exit_code": batch_code,
        "planner_exit_code": planner_code
    }

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output = report_dir / f"master_qa_workflow_{stamp}.json"
    output.write_text(json.dumps(final, indent=2), encoding="utf-8")

    print(json.dumps({
        "status": final["status"],
        "long_video": final["long_video_status"],
        "short_video": final["short_video_status"],
        "repair_components": final["repair_components"],
        "master_report": str(output),
        "automatic_repair_executed": False,
        "render_authorized": False,
        "upload_authorized": False
    }, indent=2))

    return 0 if passed else 2

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({
            "status": "MASTER_QA_EXECUTION_ERROR",
            "error": str(exc),
            "render_authorized": False,
            "upload_authorized": False
        }, indent=2))
        raise SystemExit(3)
