
from pathlib import Path
from fractions import Fraction
import hashlib
import json
import shutil
import subprocess

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
EXCLUDED_PARTS = {"__pycache__", ".git"}

def _fps(value):
    try:
        result = float(Fraction(str(value)))
        return round(result, 3) if result > 0 else None
    except Exception:
        return None

def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def _run(command, timeout=120):
    return subprocess.run(
        command, capture_output=True, text=True,
        encoding="utf-8", errors="replace",
        timeout=timeout, check=False
    )

def _authorization(path, key):
    values = set()
    names = {key, key.replace("_", "")}
    current = path.parent
    for _ in range(4):
        if not current.exists():
            break
        for report in current.glob("*.json"):
            try:
                data = json.loads(report.read_text(encoding="utf-8-sig"))
            except Exception:
                continue
            stack = [data]
            while stack:
                item = stack.pop()
                if isinstance(item, dict):
                    for name, value in item.items():
                        normalized = str(name).lower().replace("-", "_")
                        if normalized in names and isinstance(value, bool):
                            values.add(value)
                        if isinstance(value, (dict, list)):
                            stack.append(value)
                elif isinstance(item, list):
                    stack.extend(item)
        current = current.parent
    if values == {True}:
        return "TRUE"
    if values == {False}:
        return "FALSE"
    return "UNKNOWN"

def _inspect(path, ffprobe, ffmpeg, root):
    result = {
        "file": str(path),
        "name": path.name,
        "size_bytes": 0,
        "size_mb": 0,
        "resolution": "UNKNOWN",
        "fps": None,
        "duration_seconds": None,
        "video_stream": "UNKNOWN",
        "audio_stream": "UNKNOWN",
        "decode_check": "UNKNOWN",
        "file_verification": "UNKNOWN",
        "sha256": None,
        "render_gate": "HOLD",
        "render_authorized": _authorization(path, "render_authorized"),
        "upload_authorized": _authorization(path, "upload_authorized"),
        "errors": [],
    }

    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(root.resolve())
        if not resolved.is_file():
            raise ValueError("Not a regular file")
        size = resolved.stat().st_size
        result["size_bytes"] = size
        result["size_mb"] = round(size / (1024 * 1024), 2)
        if size <= 0:
            result["file_verification"] = "FAIL"
            result["render_gate"] = "FAIL"
            result["errors"].append("Empty output file")
            return result
        result["file_verification"] = "PASS"
        result["sha256"] = _sha256(resolved)
    except Exception as exc:
        result["file_verification"] = "FAIL"
        result["render_gate"] = "FAIL"
        result["errors"].append("File verification failed: " + str(exc))
        return result

    if not ffprobe:
        result["errors"].append("FFprobe unavailable")
        return result

    try:
        probe = _run([
            ffprobe, "-v", "error", "-show_format", "-show_streams",
            "-of", "json", str(resolved)
        ], timeout=45)
        if probe.returncode != 0:
            raise RuntimeError(probe.stderr[-1200:] or "FFprobe failed")
        media = json.loads(probe.stdout)
        streams = media.get("streams", [])
        videos = [s for s in streams if s.get("codec_type") == "video"]
        audios = [s for s in streams if s.get("codec_type") == "audio"]

        if not videos:
            result["video_stream"] = "FAIL"
            result["errors"].append("Video stream missing")
        else:
            video = videos[0]
            result["video_stream"] = "PASS"
            result["resolution"] = f'{video.get("width", "?")}x{video.get("height", "?")}'
            result["fps"] = _fps(video.get("avg_frame_rate") or video.get("r_frame_rate"))
        result["audio_stream"] = "PASS" if audios else "FAIL"
        if not audios:
            result["errors"].append("Audio stream missing")

        duration = media.get("format", {}).get("duration")
        if duration is not None:
            result["duration_seconds"] = round(float(duration), 3)
        elif videos and videos[0].get("duration"):
            result["duration_seconds"] = round(float(videos[0]["duration"]), 3)

        if not videos or not audios:
            result["render_gate"] = "FAIL"
            return result
    except Exception as exc:
        result["errors"].append("Probe failed: " + str(exc))
        result["render_gate"] = "FAIL"
        return result

    if not ffmpeg:
        result["errors"].append("FFmpeg unavailable; decode check skipped")
        return result

    try:
        decoded = _run([
            ffmpeg, "-v", "error", "-i", str(resolved),
            "-map", "0:v:0", "-map", "0:a:0",
            "-f", "null", "-"
        ], timeout=180)
        if decoded.returncode == 0 and not decoded.stderr.strip():
            result["decode_check"] = "PASS"
        else:
            result["decode_check"] = "FAIL"
            result["errors"].append("FFmpeg decode errors: " + decoded.stderr[-1200:])
    except subprocess.TimeoutExpired:
        result["decode_check"] = "UNKNOWN"
        result["errors"].append("Decode verification timed out")
    except Exception as exc:
        result["decode_check"] = "UNKNOWN"
        result["errors"].append("Decode verification unavailable: " + str(exc))

    checks = (
        result["file_verification"],
        result["video_stream"],
        result["audio_stream"],
        result["decode_check"],
    )
    if "FAIL" in checks:
        result["render_gate"] = "FAIL"
    elif all(value == "PASS" for value in checks):
        result["render_gate"] = "PASS"
    else:
        result["render_gate"] = "HOLD"
    return result

def build_render_intelligence_status(root):
    root = Path(root).resolve()
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    inventory = []
    seen = set()

    search_roots = [
        root / "production" / "runs",
        root / "production" / "output",
    ]
    for folder in search_roots:
        if not folder.is_dir():
            continue
        for path in folder.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in VIDEO_EXTENSIONS:
                continue
            if any(part in EXCLUDED_PARTS or part.lower().startswith("automated_visual_assets")
                   for part in path.parts):
                continue
            resolved = str(path.resolve()).lower()
            if resolved in seen:
                continue
            seen.add(resolved)
            inventory.append(_inspect(path, ffprobe, ffmpeg, root))

    counts = {
        gate: sum(1 for item in inventory if item["render_gate"] == gate)
        for gate in ("PASS", "HOLD", "FAIL")
    }
    details = [
        {"check": "Render jobs discovered", "status": str(len(inventory))},
        {"check": "FFmpeg", "status": "AVAILABLE" if ffmpeg else "NOT FOUND"},
        {"check": "FFprobe", "status": "AVAILABLE" if ffprobe else "NOT FOUND"},
        {"check": "FFmpeg version", "status": _version(ffmpeg)},
        {"check": "FFprobe version", "status": _version(ffprobe)},
        {"check": "Render gate counts", "status": str(counts)},
        {"check": "Render authorization", "status": "Per-file; separate from render gate"},
        {"check": "Upload authorization", "status": "Per-file; separate from render gate"},
    ]
    for item in inventory:
        details.append({
            "check": "Render: " + item["name"],
            "status": (
                f'{item["render_gate"]} | {item["resolution"]} | '
                f'{item["fps"]} FPS | {item["duration_seconds"]} sec | '
                f'{item["size_mb"]} MB | Video {item["video_stream"]} | '
                f'Audio {item["audio_stream"]} | Decode {item["decode_check"]} | '
                f'Render auth {item["render_authorized"]} | '
                f'Upload auth {item["upload_authorized"]}'
            )
        })
    return {
        "version": "1.0.0",
        "read_only": True,
        "job_count": len(inventory),
        "gate_counts": counts,
        "ffmpeg_available": bool(ffmpeg),
        "ffprobe_available": bool(ffprobe),
        "jobs": inventory,
        "details": details,
        "policy": "Technical verification only. PASS does not grant render or upload authorization."
    }

def _version(binary):
    if not binary:
        return "NOT FOUND"
    try:
        result = _run([binary, "-version"], timeout=10)
        return result.stdout.splitlines()[0] if result.stdout else "UNKNOWN"
    except Exception:
        return "UNKNOWN"
