from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

VERSION = "1.0.0"
MAX_RETRIES = 2

RULES = {
    "video_file_size": ("FILE_INTEGRITY", "Rebuild or recopy the rendered video."),
    "video_stream_present": ("VIDEO_RENDER", "Re-run video encoding after checking input scenes."),
    "audio_stream_present": ("AUDIO_RENDER", "Rebuild the audio/video mux."),
    "video_codec": ("VIDEO_RENDER", "Encode using H.264."),
    "audio_codec": ("AUDIO_RENDER", "Encode audio using AAC."),
    "pixel_format": ("VIDEO_RENDER", "Re-encode using yuv420p."),
    "frame_rate": ("VIDEO_RENDER", "Correct the output frame rate."),
    "video_width": ("VIDEO_RENDER", "Correct output width and aspect ratio."),
    "video_height": ("VIDEO_RENDER", "Correct output height and aspect ratio."),
    "duration": ("TIMELINE", "Reconcile scene timing, transitions and audio duration."),
    "audio_sample_rate": ("AUDIO_RENDER", "Re-encode audio at 48000 Hz."),
    "audio_channels": ("AUDIO_RENDER", "Correct audio channel configuration."),
    "captions_file_exists": ("CAPTIONS", "Restore or regenerate the caption file."),
    "captions_parse": ("CAPTIONS", "Regenerate malformed SRT cues."),
    "captions_not_empty": ("CAPTIONS", "Regenerate the missing caption content."),
    "caption_timing_and_layout": ("CAPTIONS", "Repair caption timing, overlap or line layout."),
    "audio_not_clipping": ("AUDIO_RENDER", "Apply safe loudness and peak correction."),
    "qa_execution": ("QA_INFRASTRUCTURE", "Repair the QA execution failure before retrying.")
}

def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))

def classify(report):
    failures = report.get("failures", [])
    classified = []
    for item in failures:
        name = item.get("check", "unknown")
        category, action = RULES.get(
            name, ("MANUAL_DIAGNOSIS", "Inspect the failure evidence before retrying.")
        )
        classified.append({
            "check": name,
            "category": category,
            "recommended_action": action,
            "evidence": item.get("detail")
        })
    return classified

def make_plan(items):
    categories = sorted({x["category"] for x in items})
    plan = []
    for category in categories:
        matching = [x for x in items if x["category"] == category]
        plan.append({
            "component": category,
            "failure_count": len(matching),
            "retry_limit": MAX_RETRIES,
            "actions": sorted({x["recommended_action"] for x in matching}),
            "requires_source_repair": True,
            "automatic_execution": False
        })
    return plan

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, help="Combined QA JSON report")
    parser.add_argument("--output-dir", default="reports/render_qa_gate_v1")
    args = parser.parse_args()

    source = Path(args.input).resolve()
    report = load(source)
    results = report.get("results", [])

    classified = []
    for result in results:
        for failure in result.get("failures", []):
            classified.extend(classify({"failures": [failure]}))

    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = Path.cwd() / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    retry_plan = make_plan(classified)
    status = "REPAIR_REQUIRED" if classified else "NO_REPAIR_REQUIRED"

    output = {
        "version": VERSION,
        "created_at": datetime.now().astimezone().isoformat(),
        "source_report": str(source),
        "source_status": report.get("status"),
        "status": status,
        "failure_count": len(classified),
        "max_retries_per_component": MAX_RETRIES,
        "classified_failures": classified,
        "retry_plan": retry_plan,
        "automatic_repair_executed": False,
        "render_authorized": False,
        "upload_authorized": False
    }

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    destination = output_dir / f"qa_repair_plan_{stamp}.json"
    destination.write_text(json.dumps(output, indent=2), encoding="utf-8")

    print(json.dumps({
        "status": status,
        "failure_count": len(classified),
        "repair_components": [x["component"] for x in retry_plan],
        "report": str(destination),
        "automatic_repair_executed": False
    }, indent=2))

    return 0

if __name__ == "__main__":
    raise SystemExit(main())
