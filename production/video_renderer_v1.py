from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def probe_duration(audio: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("ffprobe is required and must be available on PATH.")
    result = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(audio)],
        capture_output=True, text=True, check=True,
    )
    duration = float(result.stdout.strip())
    if duration <= 0:
        raise RuntimeError("Audio duration is invalid.")
    return duration


def ffconcat_quote(path: Path) -> str:
    value = str(path.resolve()).replace("\\", "/")
    return "'" + value.replace("'", "'\\''") + "'"


def create_video(topic_id: str, label: str, draft: Path, visual_manifest: Path,
                 voice_manifest: Path, output_dir: Path):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg is required and must be available on PATH.")

    visual = read_json(visual_manifest)
    voice = read_json(voice_manifest)
    package_dir = visual_manifest.parent
    audio_record = (voice.get("audio") or {}).get(label)
    if not audio_record:
        raise RuntimeError(f"{label} voiceover is missing.")

    audio = Path(audio_record.get("file", "")).resolve()
    if not inside(audio, draft) or not audio.is_file():
        raise FileNotFoundError("Voiceover audio is missing or outside the draft directory.")

    category = "long_scene" if label == "long" else "short_scene"
    assets = [
        item for item in visual.get("assets", [])
        if item.get("category") == category
        and item.get("status") == "AUTOMATED_TECHNICAL_PASS"
    ]
    assets.sort(key=lambda item: str(item.get("scene_id", "")))
    if not assets:
        raise RuntimeError(f"No passing {category} visual assets.")

    paths = []
    for item in assets:
        candidate = (package_dir / str(item.get("asset_path", ""))).resolve()
        if not inside(candidate, package_dir) or not candidate.is_file():
            raise RuntimeError("Visual asset path is missing or escapes its package.")
        paths.append(candidate)

    duration = probe_duration(audio)
    per_scene = duration / len(paths)
    concat_file = output_dir / f"{label}_scenes.ffconcat"
    lines = ["ffconcat version 1.0"]
    for path in paths:
        lines.extend([f"file {ffconcat_quote(path)}", f"duration {per_scene:.6f}"])
    lines.append(f"file {ffconcat_quote(paths[-1])}")
    concat_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    width, height = (1920, 1080) if label == "long" else (1080, 1920)
    output = output_dir / f"{label}_video.mp4"
    command = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-i", str(audio),
        "-vf", f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},fps=30,format=yuv420p",
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "medium", "-tune", "stillimage",
        "-c:a", "aac", "-b:a", "192k", "-shortest",
        "-movflags", "+faststart", str(output),
    ]
    subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True)
    if not output.is_file() or output.stat().st_size < 10000:
        raise RuntimeError(f"{label} MP4 output is missing or unexpectedly small.")
    return {
        "file": str(output),
        "bytes": output.stat().st_size,
        "duration_seconds": round(duration, 2),
        "visual_scenes": len(paths),
        "resolution": f"{width}x{height}",
        "codec": "H.264/AAC",
    }


def main():
    parser = argparse.ArgumentParser(
        description="Assemble passing still-scene visuals and voiceover into MP4."
    )
    parser.add_argument("--topic-id", required=True)
    parser.add_argument("--authorize-render", action="store_true",
                        help="Explicitly authorize local MP4 rendering after all gates pass.")
    args = parser.parse_args()

    from research_approval_guard_v1 import require_research_approval
    require_research_approval(args.topic_id)

    if not args.authorize_render:
        print("DRY RUN: rendering not authorized; no MP4 created.")
        return 0

    reports = list((ROOT / "reports" / "phase2_runs").glob("*/phase2_pipeline_report.json"))
    reports = [p for p in reports if read_json(p).get("topic_id") == args.topic_id]
    if not reports:
        raise FileNotFoundError("Phase 2 pipeline report not found.")
    pipeline_path = max(reports, key=lambda p: p.stat().st_mtime)
    pipeline = read_json(pipeline_path)
    if pipeline.get("status") != "VOICEOVER_PASS_RENDER_PENDING":
        raise RuntimeError("Rendering blocked: all script, visual, originality and voiceover gates must pass.")
    if pipeline.get("render_authorized") is not True:
        raise RuntimeError("Explicit render authorization flag is missing.")
    if any(pipeline.get(key) is not False for key in (
        "production_approved", "upload_authorized", "public_upload_authorization"
    )):
        raise RuntimeError("Unexpected approval flags; refusing to render.")

    draft = Path(pipeline.get("draft_directory", "")).resolve()
    expected = (ROOT / "production" / "runs" / args.topic_id / "drafts").resolve()
    if not inside(draft, expected):
        raise RuntimeError("Draft path is outside the topic workspace.")

    visual_reports = sorted(
        draft.glob("automated_visual_assets_v1_*/asset_manifest.json"),
        key=lambda p: p.stat().st_mtime, reverse=True,
    )
    voice_reports = sorted(
        draft.glob("voiceover_v1_*/voiceover_manifest.json"),
        key=lambda p: p.stat().st_mtime, reverse=True,
    )
    if not visual_reports or not voice_reports:
        raise FileNotFoundError("Passing visual or voiceover manifest is missing.")
    visual_report = visual_reports[0]
    voice_report = voice_reports[0]
    if read_json(voice_report).get("status") != "VOICEOVER_TECHNICAL_PASS":
        raise RuntimeError("Voiceover report is not a technical PASS.")

    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
    out_dir = draft / f"render_v1_{stamp}"
    out_dir.mkdir(parents=True, exist_ok=False)
    results = {}
    for label in ("long", "short"):
        results[label] = create_video(
            args.topic_id, label, draft, visual_report, voice_report, out_dir
        )

    manifest = {
        "version": "1.0.0",
        "topic_id": args.topic_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "pipeline_report": str(pipeline_path),
        "visual_manifest": str(visual_report),
        "voiceover_manifest": str(voice_report),
        "render_method": "still_scene_slideshow_with_voiceover",
        "videos": results,
        "limitations": [
            "This renderer assembles still procedural scenes; it does not generate motion footage.",
            "No captions, background music, or advanced transitions are included.",
            "Audio/video technical output does not establish editorial or semantic quality.",
            "YouTube upload is not performed or authorized.",
        ],
        "production_approved": False,
        "render_authorized": True,
        "upload_authorized": False,
        "public_upload_authorized": False,
    }
    manifest_path = out_dir / "render_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print("RENDER COMPLETE:", out_dir)
    print("LONG:", results["long"]["file"])
    print("SHORT:", results["short"]["file"])
    print("UPLOAD AUTHORIZED: False")
    print("MANIFEST:", manifest_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
