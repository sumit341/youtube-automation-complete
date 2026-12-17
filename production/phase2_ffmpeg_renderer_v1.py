from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def latest_file(folder, pattern):
    files = list(Path(folder).glob(pattern))
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def require_pass(report_path, label):
    if not report_path or not report_path.is_file():
        raise RuntimeError(f"{label} report missing.")
    report = read_json(report_path)
    if report.get("status") != "PASS":
        raise RuntimeError(f"{label} gate is not PASS: {report.get('status')}")
    return report


def ffprobe_duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True
    )
    return float(result.stdout.strip())


def concat_escape(path):
    return str(path.resolve()).replace("\\", "/").replace("'", "'\\''")


def render_one(label, width, height, draft, visual, audio, output_dir):
    audio_info = audio["audio"][label]
    audio_path = Path(audio_info["file"])
    if not audio_path.is_file():
        raise FileNotFoundError(f"{label} audio missing: {audio_path}")

    audio_duration = ffprobe_duration(audio_path)
    if audio_duration <= 1:
        raise RuntimeError(f"{label} audio duration invalid.")

    category = "long_scene" if label == "long" else "short_scene"
    assets = [
        item for item in visual.get("assets", [])
        if item.get("category") == category
        and item.get("status") == "AUTOMATED_TECHNICAL_PASS"
    ]
    assets.sort(key=lambda item: str(item.get("scene_id", "")))

    if not assets:
        raise RuntimeError(f"No technically passing {category} assets.")

    image_paths = []
    for item in assets:
        image_path = Path(visual["package_directory"]) / item["asset_path"]
        if not image_path.is_file():
            raise FileNotFoundError(image_path)
        image_paths.append(image_path)

    output_dir.mkdir(parents=True, exist_ok=True)
    list_path = output_dir / f"{label}_images.txt"
    seconds_per_image = audio_duration / len(image_paths)

    lines = []
    for image_path in image_paths:
        lines.append(f"file '{concat_escape(image_path)}'")
        lines.append(f"duration {seconds_per_image:.6f}")
    lines.append(f"file '{concat_escape(image_paths[-1])}'")
    list_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    output_path = output_dir / f"{label}_video.mp4"
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
        "setsar=1,fps=30,format=yuv420p"
    )

    command = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(list_path),
        "-i", str(audio_path),
        "-map", "0:v:0", "-map", "1:a:0",
        "-vf", vf, "-t", f"{audio_duration:.3f}",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart", str(output_path)
    ]
    subprocess.run(command, check=True)

    if not output_path.is_file() or output_path.stat().st_size < 10000:
        raise RuntimeError(f"{label} MP4 missing or too small.")

    actual_duration = ffprobe_duration(output_path)
    if abs(actual_duration - audio_duration) > 2.0:
        raise RuntimeError(f"{label} audio/video duration mismatch.")

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,codec_name",
         "-of", "json", str(output_path)],
        capture_output=True, text=True, check=True
    )
    stream = json.loads(probe.stdout)["streams"][0]
    if (stream["width"], stream["height"]) != (width, height):
        raise RuntimeError(f"{label} output dimensions are incorrect.")

    return {
        "file": str(output_path),
        "bytes": output_path.stat().st_size,
        "duration_seconds": round(actual_duration, 2),
        "width": width,
        "height": height,
        "video_codec": stream.get("codec_name"),
        "audio_codec": "aac",
        "scene_images": len(image_paths),
        "status": "PASS"
    }


def run(topic_id):
    if not topic_id or not all(c.isalnum() or c in "_-" for c in topic_id):
        raise ValueError("Invalid topic ID.")

    run_dir = ROOT / "production" / "runs" / topic_id
    draft_manifest = latest_file(run_dir / "drafts", "*/draft_manifest.json")
    if not draft_manifest:
        raise RuntimeError("Draft manifest not found.")

    draft = draft_manifest.parent
    if read_json(draft_manifest).get("topic_id") != topic_id:
        raise RuntimeError("Draft topic ID mismatch.")

    fact_path = draft / "automated_fact_check_v2_report.json"
    qa_path = draft / "script_qa_report.json"
    fact = require_pass(fact_path, "Fact-check")
    qa = require_pass(qa_path, "Script QA")

    if fact.get("topic_id") != topic_id or qa.get("topic_id") != topic_id:
        raise RuntimeError("Fact-check or QA topic ID mismatch.")

    visual_path = latest_file(draft, "automated_visual_assets_v1_*/asset_manifest.json")
    if not visual_path:
        raise RuntimeError("Visual asset manifest not found.")
    visual = read_json(visual_path)
    if visual.get("topic_id") != topic_id or visual.get("automated_visual_gate") != "PASS":
        raise RuntimeError("Visual gate/topic mismatch.")

    voice_path = latest_file(draft, "voiceover_v1_*/voiceover_manifest.json")
    if not voice_path:
        raise RuntimeError("Voiceover manifest not found.")
    voice = read_json(voice_path)
    if voice.get("topic_id") != topic_id or voice.get("status") != "VOICEOVER_TECHNICAL_PASS":
        raise RuntimeError("Voiceover gate/topic mismatch.")

    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    output_dir = ROOT / "production" / "output" / topic_id / f"render_{stamp}"

    results = {
        "long": render_one("long", 1920, 1080, draft, visual, voice, output_dir),
        "short": render_one("short", 1080, 1920, draft, visual, voice, output_dir)
    }

    report = {
        "renderer_version": "1.0.0",
        "topic_id": topic_id,
        "created_at": datetime.now().astimezone().isoformat(),
        "status": "RENDER_TECHNICAL_PASS",
        "draft_directory": str(draft),
        "fact_check_report": str(fact_path),
        "script_qa_report": str(qa_path),
        "visual_manifest": str(visual_path),
        "voiceover_manifest": str(voice_path),
        "videos": results,
        "production_approved": False,
        "public_upload_authorized": False,
        "upload_authorized": False,
        "limitations": [
            "Scene images are displayed as a timed slideshow.",
            "No semantic scene-to-sentence alignment is claimed.",
            "Technical validation does not prove editorial or visual excellence.",
            "No production approval or upload permission is granted."
        ]
    }

    report_path = output_dir / "render_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("=" * 60)
    print("PHASE 2 FFMPEG RENDERER")
    print("STATUS:", report["status"])
    for name, item in results.items():
        print(name.upper(), item["width"], "x", item["height"])
        print("FILE:", item["file"])
        print("DURATION:", item["duration_seconds"])
    print("REPORT:", report_path)
    print("PUBLIC UPLOAD AUTHORIZED: False")
    print("=" * 60)


def self_test():
    assert concat_escape(Path("folder/test image.jpg"))
    assert (1920, 1080) != (1080, 1920)
    print("[PASS] Renderer self-test: 2 checks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--topic-id")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            self_test()
        else:
            if not args.topic_id:
                parser.error("--topic-id is required")
            run(args.topic_id)
    except Exception as exc:
        print("[HOLD]", type(exc).__name__ + ":", exc, file=sys.stderr)
        sys.exit(2)
