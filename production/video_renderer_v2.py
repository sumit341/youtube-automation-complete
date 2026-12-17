from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from datetime import datetime
from pathlib import Path

VERSION = "2.0.0"
TOPIC = "us_paycheck_margin_001"
DRAFT_REL = Path("production/runs") / TOPIC / "drafts/20261120_162717"
VISUAL_REL = DRAFT_REL / "automated_visual_assets_v1_20261120_164051/asset_manifest.json"
VOICE_REL = DRAFT_REL / "voiceover_v1_20261120_170332/voiceover_manifest.json"
CAPTION_REL = DRAFT_REL / "captions_v1_2_20261129_152220/caption_package_manifest_v1_2_1.json"
FPS = 30
TRANSITION = 0.65
PRODUCTION = Path("production")
REPORTS = Path("reports/renderer_v2")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"Required manifest missing: {path}")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def run_json(command: list[str]) -> dict:
    result = subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8",
        errors="replace", check=False
    )
    if result.returncode:
        raise RuntimeError(
            f"Command failed ({result.returncode}): {' '.join(command)}\n"
            f"{result.stderr[-3000:]}"
        )
    return json.loads(result.stdout)


def probe(path: Path) -> dict:
    return run_json([
        "ffprobe", "-v", "error", "-show_format", "-show_streams",
        "-of", "json", str(path)
    ])


def duration_of(probe_data: dict) -> float:
    value = probe_data.get("format", {}).get("duration")
    if value is None:
        raise ValueError("FFprobe did not report media duration")
    return float(value)


def resolve_path(root: Path, value: str | Path) -> Path:
    p = Path(value)
    return p.resolve() if p.is_absolute() else (root / p).resolve()


def latest_phase2(root: Path) -> tuple[Path, dict]:
    paths = list((root / "reports/phase2_runs").glob("*/phase2_pipeline_report.json"))
    matches = []
    for p in paths:
        try:
            data = read_json(p)
            if data.get("topic_id") == TOPIC:
                matches.append((p, data))
        except Exception:
            continue
    if not matches:
        raise RuntimeError("No Phase 2 report found for this topic")
    return max(matches, key=lambda x: x[0].stat().st_mtime)


def ffmpeg_filter_path(path: Path) -> str:
    # FFmpeg filter parser needs Windows drive colon escaped.
    value = path.resolve().as_posix()
    value = value.replace(":", r"\:")
    value = value.replace("'", r"\'")
    return value


def build_filter_graph(image_count: int, width: int, height: int,
                       segment_duration: float, audio_index: int,
                       caption_path: Path, label: str) -> str:
    frames = max(1, round(segment_duration * FPS))
    parts = []

    for i in range(image_count):
        # Each still receives a restrained, continuous zoom.
        motion = (
            f"[{i}:v]"
            f"scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},"
            f"zoompan=z='min(1+0.00022*on,1.055)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d=1:s={width}x{height}:fps={FPS},"
            f"setsar=1,fps={FPS},format=yuv420p[v{i}]"
        )
        parts.append(motion)

    current = "v0"
    for i in range(1, image_count):
        out = f"xf{i}"
        offset = i * (segment_duration - TRANSITION)
        parts.append(
            f"[{current}][v{i}]xfade=transition=fade:"
            f"duration={TRANSITION}:offset={offset:.6f}[{out}]"
        )
        current = out

    font_size = 48 if label == "long" else 58
    margin_v = 65 if label == "long" else 230
    subtitle_path = ffmpeg_filter_path(caption_path)
    parts.append(
        f"[{current}]subtitles=filename='{subtitle_path}':"
        f"force_style='FontName=Arial,FontSize={font_size},"
        f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
        f"BorderStyle=1,Outline=3,Shadow=1,Alignment=2,"
        f"MarginV={margin_v},WrapStyle=2'[vout]"
    )
    parts.append(
        f"[{audio_index}:a]aresample=async=1:first_pts=0[aout]"
    )
    return ";".join(parts)


def inspect_inputs(root: Path) -> dict:
    visual_path = root / VISUAL_REL
    voice_path = root / VOICE_REL
    caption_path = root / CAPTION_REL

    visual = read_json(visual_path)
    voice = read_json(voice_path)
    captions = read_json(caption_path)
    phase_path, phase = latest_phase2(root)

    if visual.get("topic_id") != TOPIC:
        raise RuntimeError("Visual manifest topic mismatch")
    if visual.get("automated_visual_gate") != "PASS":
        raise RuntimeError("Visual automated gate did not pass")
    if visual.get("approval", {}).get("automated_technical_gate_pass") is not True:
        raise RuntimeError("Visual technical approval flag is not PASS")
    if voice.get("topic_id") != TOPIC:
        raise RuntimeError("Voice manifest topic mismatch")
    if voice.get("status") != "VOICEOVER_TECHNICAL_PASS":
        raise RuntimeError("Voiceover technical status is not PASS")
    if captions.get("topic_id") != TOPIC:
        raise RuntimeError("Caption package topic mismatch")
    if captions.get("package_status") != "CAPTION_PACKAGE_PASS":
        raise RuntimeError("Caption package status is not PASS")
    if captions.get("word_level_alignment_verified") is True:
        alignment_note = "Manifest says word-level alignment verified"
    else:
        alignment_note = "Estimated chunk-weighted timing; NOT forced word-level alignment"

    package_dir = resolve_path(
        root, visual.get("package_directory", visual_path.parent)
    )
    scenes = {}
    for label, category, expected_count, width, height in (
        ("long", "long_scene", 8, 1920, 1080),
        ("short", "short_scene", 4, 1080, 1920),
    ):
        assets = [
            x for x in visual.get("assets", [])
            if x.get("category") == category
        ]
        assets.sort(key=lambda x: x.get("scene_id", ""))
        if len(assets) != expected_count:
            raise RuntimeError(
                f"{label}: expected {expected_count} scenes, found {len(assets)}"
            )

        scene_records = []
        for item in assets:
            if item.get("status") != "AUTOMATED_TECHNICAL_PASS":
                raise RuntimeError(f"Scene not approved: {item.get('scene_id')}")
            image_path = resolve_path(package_dir, item["asset_path"])
            if not image_path.is_file():
                raise FileNotFoundError(f"Scene image missing: {image_path}")
            actual_hash = sha256(image_path)
            if actual_hash.lower() != str(item.get("sha256", "")).lower():
                raise RuntimeError(f"Scene hash mismatch: {item.get('scene_id')}")
            image_info = probe(image_path)
            stream = next(
                (s for s in image_info.get("streams", [])
                 if s.get("codec_type") == "video"), None
            )
            if not stream:
                raise RuntimeError(f"No image stream: {image_path}")
            if (stream.get("width"), stream.get("height")) != (width, height):
                raise RuntimeError(f"Unexpected dimensions: {image_path}")
            scene_records.append({
                "scene_id": item.get("scene_id"),
                "section": item.get("section"),
                "narration_excerpt": item.get("narration_excerpt"),
                "path": str(image_path),
                "sha256": actual_hash,
                "width": width,
                "height": height,
            })
        scenes[label] = scene_records

    audio_records = {}
    for label in ("long", "short"):
        item = voice["audio"][label]
        audio_path = resolve_path(root, item["file"])
        if not audio_path.is_file():
            raise FileNotFoundError(f"{label} voiceover missing: {audio_path}")
        actual_hash = sha256(audio_path)
        if actual_hash.lower() != str(item.get("sha256", "")).lower():
            raise RuntimeError(f"{label} voiceover hash mismatch")
        audio_probe = probe(audio_path)
        audio_stream = next(
            (s for s in audio_probe.get("streams", [])
             if s.get("codec_type") == "audio"), None
        )
        if not audio_stream:
            raise RuntimeError(f"{label} voiceover has no audio stream")
        audio_duration = duration_of(audio_probe)
        if abs(audio_duration - float(item["duration_seconds"])) > 0.75:
            raise RuntimeError(f"{label} audio duration differs from manifest")
        audio_records[label] = {
            "path": str(audio_path),
            "sha256": actual_hash,
            "duration_seconds": audio_duration,
            "sample_rate": audio_stream.get("sample_rate"),
            "channels": audio_stream.get("channels"),
        }

    caption_records = {}
    for label, key in (
        ("long", "long_captions"),
        ("short", "short_captions"),
    ):
        item = captions[key]
        path = (caption_path.parent / item["file"]).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"{label} caption file missing")
        actual_hash = sha256(path)
        if actual_hash.lower() != str(item["sha256"]).lower():
            raise RuntimeError(f"{label} caption hash mismatch")
        caption_records[label] = {
            "path": str(path),
            "sha256": actual_hash,
            "cue_count": item.get("cue_count"),
            "minimum_cue_duration": item.get("minimum_cue_duration"),
        }

    return {
        "visual_manifest": str(visual_path),
        "voice_manifest": str(voice_path),
        "caption_manifest": str(caption_path),
        "phase2_report": str(phase_path),
        "phase2_status": phase.get("status"),
        "phase2_authorization": {
            "production_approved": phase.get("production_approved"),
            "render_authorized": phase.get("render_authorized"),
            "upload_authorized": phase.get("upload_authorized"),
            "public_upload_authorization": phase.get("public_upload_authorization"),
        },
        "visual_generation_method": visual.get("generation_method"),
        "external_media_used": visual.get("external_media_used"),
        "voice_pronunciation_semantic_verification":
            voice.get("pronunciation_semantic_verification"),
        "caption_timing_note": alignment_note,
        "scenes": scenes,
        "audio": audio_records,
        "captions": caption_records,
    }


def render_one(root: Path, label: str, inputs: dict, output_dir: Path) -> dict:
    width, height = (1920, 1080) if label == "long" else (1080, 1920)
    scenes = inputs["scenes"][label]
    audio = inputs["audio"][label]
    caption = inputs["captions"][label]
    audio_duration = float(audio["duration_seconds"])
    count = len(scenes)
    segment_duration = (audio_duration + (count - 1) * TRANSITION) / count
    audio_index = count

    command = ["ffmpeg", "-hide_banner", "-y"]
    for scene in scenes:
        command += [
            "-loop", "1", "-framerate", str(FPS),
            "-t", f"{segment_duration:.6f}", "-i", scene["path"]
        ]
    command += ["-i", audio["path"]]

    graph = build_filter_graph(
        count, width, height, segment_duration, audio_index,
        Path(caption["path"]), label
    )
    output_path = output_dir / f"{TOPIC}_{label}_v2.mp4"
    command += [
        "-filter_complex", graph,
        "-map", "[vout]", "-map", "[aout]",
        "-t", f"{audio_duration:.3f}",
        "-r", str(FPS), "-fps_mode", "cfr",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-ar", "48000", "-movflags", "+faststart",
        str(output_path),
    ]

    result = subprocess.run(command, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode:
        raise RuntimeError(
            f"{label} render failed ({result.returncode}):\n"
            f"{result.stderr[-5000:]}"
        )
    if not output_path.is_file() or output_path.stat().st_size < 100_000:
        raise RuntimeError(f"{label} output missing or implausibly small")

    data = probe(output_path)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    sound = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video or not sound:
        raise RuntimeError(f"{label}: output missing video or audio stream")
    if video.get("codec_name") != "h264":
        raise RuntimeError(f"{label}: unexpected video codec")
    if sound.get("codec_name") != "aac":
        raise RuntimeError(f"{label}: unexpected audio codec")
    if (video.get("width"), video.get("height")) != (width, height):
        raise RuntimeError(f"{label}: output dimensions incorrect")
    if video.get("pix_fmt") != "yuv420p":
        raise RuntimeError(f"{label}: pixel format incorrect")
    if video.get("r_frame_rate") != "30/1":
        raise RuntimeError(f"{label}: frame rate is not 30 FPS")
    output_duration = duration_of(data)
    if abs(output_duration - audio_duration) > 1.25:
        raise RuntimeError(f"{label}: output duration mismatch")

    return {
        "status": "RENDER_AND_TECHNICAL_VALIDATION_PASS",
        "file": str(output_path),
        "sha256": sha256(output_path),
        "size_bytes": output_path.stat().st_size,
        "duration_seconds": output_duration,
        "width": width,
        "height": height,
        "fps": video.get("r_frame_rate"),
        "video_codec": video.get("codec_name"),
        "pixel_format": video.get("pix_fmt"),
        "audio_codec": sound.get("codec_name"),
        "audio_sample_rate": sound.get("sample_rate"),
        "audio_channels": sound.get("channels"),
        "transition_seconds": TRANSITION,
        "scene_count": count,
        "caption_file": caption["path"],
        "caption_sha256": caption["sha256"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Renderer v2 — preflight by default; rendering requires explicit authorization."
    )
    parser.add_argument("--topic-id", default=TOPIC)
    parser.add_argument("--authorize-render", action="store_true")
    args = parser.parse_args()

    root = Path.cwd().resolve()
    if args.topic_id != TOPIC:
        raise SystemExit("This first Renderer v2 build is locked to the verified pilot topic.")

    ffmpeg = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True)
    ffprobe = subprocess.run(["ffprobe", "-version"], capture_output=True, text=True)
    if ffmpeg.returncode or ffprobe.returncode:
        raise SystemExit("FFmpeg and FFprobe must both be available on PATH.")

    created = datetime.now().astimezone().isoformat()
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    report = {
        "renderer": "video_renderer_v2",
        "version": VERSION,
        "topic_id": TOPIC,
        "created_at": created,
        "mode": "AUTHORIZED_RENDER" if args.authorize_render else "PREFLIGHT_DRY_RUN",
        "status": "PREFLIGHT_RUNNING",
        "production_approved": False,
        "render_authorized": False,
        "upload_authorized": False,
        "public_upload_authorized": False,
        "rendered_outputs": {},
        "errors": [],
    }

    try:
        inputs = inspect_inputs(root)
        report["inputs"] = inputs

        if inputs["phase2_status"] != "VOICEOVER_PASS_RENDER_PENDING":
            raise RuntimeError(
                "Latest Phase 2 report is not VOICEOVER_PASS_RENDER_PENDING"
            )

        auth = inputs["phase2_authorization"]
        if args.authorize_render:
            if auth.get("production_approved") is not True:
                raise RuntimeError("Production approval is not explicitly true.")
            if auth.get("render_authorized") is not True:
                raise RuntimeError("Render authorization is not explicitly true.")
            if auth.get("upload_authorized") is True:
                raise RuntimeError("Unexpected upload authorization; renderer refuses.")
            if auth.get("public_upload_authorization") is True:
                raise RuntimeError("Unexpected public upload authorization; renderer refuses.")

            output_dir = root / "production/renders_v2" / TOPIC / run_id
            output_dir.mkdir(parents=True, exist_ok=False)
            for label in ("long", "short"):
                report["rendered_outputs"][label] = render_one(
                    root, label, inputs, output_dir
                )
            report["status"] = "RENDER_V2_PASS"
            report["render_authorized"] = True
            report["production_approved"] = True
        else:
            # Build and validate timing/filter plans without rendering.
            plans = {}
            for label in ("long", "short"):
                count = len(inputs["scenes"][label])
                audio_duration = inputs["audio"][label]["duration_seconds"]
                segment = (audio_duration + (count - 1) * TRANSITION) / count
                plans[label] = {
                    "scene_count": count,
                    "audio_duration_seconds": audio_duration,
                    "scene_segment_seconds": round(segment, 6),
                    "transition_seconds": TRANSITION,
                    "target_resolution": "1920x1080" if label == "long" else "1080x1920",
                    "target_fps": FPS,
                    "caption_file": inputs["captions"][label]["path"],
                    "estimated_output_duration_seconds":
                        round(count * segment - (count - 1) * TRANSITION, 3),
                }
            report["plans"] = plans
            report["status"] = "PREFLIGHT_PASS_RENDER_NOT_AUTHORIZED"

    except Exception as exc:
        report["status"] = "PREFLIGHT_OR_RENDER_FAILED"
        report["errors"].append(f"{type(exc).__name__}: {exc}")

    report_dir = root / REPORTS
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"{TOPIC}_{run_id}_v2.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("\n========== RENDERER V2 RESULT ==========")
    print(json.dumps({
        "status": report["status"],
        "mode": report["mode"],
        "report": str(report_path),
        "errors": report["errors"],
        "plans": report.get("plans"),
        "rendered_outputs": report.get("rendered_outputs"),
        "authorization_flags": {
            "production_approved": report["production_approved"],
            "render_authorized": report["render_authorized"],
            "upload_authorized": report["upload_authorized"],
            "public_upload_authorized": report["public_upload_authorized"],
        }
    }, indent=2, ensure_ascii=False))
    return 0 if report["status"] in (
        "PREFLIGHT_PASS_RENDER_NOT_AUTHORIZED", "RENDER_V2_PASS"
    ) else 1


if __name__ == "__main__":
    sys.exit(main())
