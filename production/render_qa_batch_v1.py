from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

def run_one(script, label, video, captions, width, height, expected, report_dir):
    command = [
        sys.executable, str(script),
        "--video", str(video),
        "--width", str(width),
        "--height", str(height),
        "--fps", "30",
        "--label", label,
        "--report-dir", str(report_dir)
    ]
    if captions:
        command += ["--captions", str(captions)]
    if expected is not None:
        command += ["--expected-duration", str(expected)]

    result = subprocess.run(command, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    try:
        data = json.loads(result.stdout)
    except Exception:
        data = {
            "status": "QA_EXECUTION_ERROR",
            "stdout": result.stdout[-3000:],
            "stderr": result.stderr[-3000:]
        }
    return {
        "label": label,
        "exit_code": result.returncode,
        "status": data.get("status", "QA_EXECUTION_ERROR"),
        "report": data.get("report"),
        "summary": data.get("summary"),
        "failures": data.get("failures", []),
        "warnings": data.get("warnings", [])
    }

def main():
    ap = argparse.ArgumentParser(description="Combined long + Shorts render QA")
    ap.add_argument("--long-video", required=True)
    ap.add_argument("--short-video", required=True)
    ap.add_argument("--long-captions")
    ap.add_argument("--short-captions")
    ap.add_argument("--long-duration", type=float)
    ap.add_argument("--short-duration", type=float)
    ap.add_argument("--report-dir", default="reports/render_qa_gate_v1")
    args = ap.parse_args()

    root = Path.cwd()
    script = root / "production/render_qa_gate_v1.py"
    report_dir = Path(args.report_dir)
    if not report_dir.is_absolute():
        report_dir = root / report_dir
    report_dir.mkdir(parents=True, exist_ok=True)

    results = [
        run_one(script, "long_video", args.long_video, args.long_captions,
                1920, 1080, args.long_duration, report_dir),
        run_one(script, "short_video", args.short_video, args.short_captions,
                1080, 1920, args.short_duration, report_dir)
    ]

    passed = all(x["status"] == "RENDER_QA_PASS" for x in results)
    report = {
        "version": "1.0.0",
        "created_at": datetime.now().astimezone().isoformat(),
        "status": "BATCH_RENDER_QA_PASS" if passed else "BATCH_RENDER_QA_REJECTED",
        "production_authorized": False,
        "upload_authorized": False,
        "results": results
    }

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output = report_dir / f"combined_render_qa_{stamp}.json"
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(json.dumps({
        "status": report["status"],
        "long_video": results[0]["status"],
        "short_video": results[1]["status"],
        "combined_report": str(output),
        "production_authorized": False,
        "upload_authorized": False
    }, indent=2))

    return 0 if passed else 2

if __name__ == "__main__":
    raise SystemExit(main())
