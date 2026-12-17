from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

VERSION = "1.0.0"

def run(command):
    p = subprocess.run(command, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr

def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def probe(path):
    rc, out, err = run([
        "ffprobe", "-v", "error", "-show_format",
        "-show_streams", "-of", "json", str(path)
    ])
    if rc:
        raise RuntimeError("FFprobe failed: " + err[-2000:])
    return json.loads(out)

def timestamp(value):
    h, m, rest = value.split(":")
    s, ms = rest.split(",")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000

def parse_srt(path):
    content = path.read_text(encoding="utf-8-sig").strip()
    blocks = re.split(r"\r?\n\s*\r?\n", content)
    cues = []
    errors = []
    pattern = re.compile(
        r"^\s*(\d+)\s*\r?\n"
        r"(\d{2}:\d{2}:\d{2},\d{3})\s*-->\s*"
        r"(\d{2}:\d{2}:\d{2},\d{3})\s*\r?\n"
        r"([\s\S]+?)\s*$"
    )
    for block in blocks:
        match = pattern.match(block)
        if not match:
            errors.append("Malformed SRT block: " + block[:80].replace("\n", " "))
            continue
        index, start, end, text = match.groups()
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        cues.append({
            "index": int(index),
            "start": timestamp(start),
            "end": timestamp(end),
            "text": "\n".join(lines),
            "lines": lines
        })
    return cues, errors

def diagnostic(video, vf, label):
    rc, out, err = run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
        "-vf", vf, "-an", "-f", "null", "-"
    ])
    return {
        "label": label,
        "return_code": rc,
        "detected": bool(
            re.search(r"(black_start|freeze_start)", err)
        ),
        "log_excerpt": err[-2500:]
    }

def audio_analysis(video):
    rc, out, err = run([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(video),
        "-vn", "-af", "volumedetect,silencedetect=noise=-50dB:d=1",
        "-f", "null", "-"
    ])
    max_match = re.search(r"max_volume:\s*(-?[\d.]+)\s*dB", err)
    mean_match = re.search(r"mean_volume:\s*(-?[\d.]+)\s*dB", err)
    silence = re.findall(r"silence_start:\s*([\d.]+)", err)
    return {
        "return_code": rc,
        "max_volume_db": float(max_match.group(1)) if max_match else None,
        "mean_volume_db": float(mean_match.group(1)) if mean_match else None,
        "silence_intervals_detected": len(silence),
        "log_excerpt": err[-2500:]
    }

def main():
    ap = argparse.ArgumentParser(description="Automated rendered-video QA gate")
    ap.add_argument("--video", required=True)
    ap.add_argument("--captions")
    ap.add_argument("--expected-duration", type=float)
    ap.add_argument("--width", type=int)
    ap.add_argument("--height", type=int)
    ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--label", default="video")
    ap.add_argument("--report-dir", default="reports/render_qa_gate_v1")
    args = ap.parse_args()

    video = Path(args.video).resolve()
    captions = Path(args.captions).resolve() if args.captions else None
    report_dir = Path(args.report_dir)
    if not report_dir.is_absolute():
        report_dir = (Path.cwd() / report_dir).resolve()
    report_dir.mkdir(parents=True, exist_ok=True)

    checks, warnings, failures = [], [], []

    def check(name, passed, detail):
        item = {"check": name, "passed": bool(passed), "detail": detail}
        checks.append(item)
        if not passed:
            failures.append(item)

    report = {
        "version": VERSION,
        "label": args.label,
        "created_at": datetime.now().astimezone().isoformat(),
        "video": str(video),
        "captions": str(captions) if captions else None,
        "checks": checks,
        "warnings": warnings,
        "failures": failures
    }

    try:
        check("video_exists", video.is_file(),
              str(video))
        if not video.is_file():
            raise FileNotFoundError(video)

        size = video.stat().st_size
        check("video_file_size", size > 100_000,
              {"bytes": size, "minimum": 100_001})

        media = probe(video)
        streams = media.get("streams", [])
        vstreams = [s for s in streams if s.get("codec_type") == "video"]
        astreams = [s for s in streams if s.get("codec_type") == "audio"]

        check("video_stream_present", bool(vstreams), len(vstreams))
        check("audio_stream_present", bool(astreams), len(astreams))
        if not vstreams or not astreams:
            raise RuntimeError("Required video/audio stream missing")

        v = vstreams[0]
        a = astreams[0]
        duration = float(media["format"]["duration"])
        width, height = int(v["width"]), int(v["height"])
        fps_text = v.get("avg_frame_rate", "0/1")
        numerator, denominator = fps_text.split("/")
        fps = float(numerator) / float(denominator) if float(denominator) else 0

        check("video_codec", v.get("codec_name") == "h264", v.get("codec_name"))
        check("audio_codec", a.get("codec_name") == "aac", a.get("codec_name"))
        check("pixel_format", v.get("pix_fmt") == "yuv420p", v.get("pix_fmt"))
        check("frame_rate", abs(fps - args.fps) <= 0.05,
              {"actual": fps, "expected": args.fps})

        if args.width:
            check("video_width", width == args.width,
                  {"actual": width, "expected": args.width})
        if args.height:
            check("video_height", height == args.height,
                  {"actual": height, "expected": args.height})
        if args.expected_duration is not None:
            delta = abs(duration - args.expected_duration)
            check("duration", delta <= 1.25,
                  {"actual": duration, "expected": args.expected_duration,
                   "difference": delta, "tolerance": 1.25})

        check("audio_sample_rate", int(a.get("sample_rate", 0)) == 48000,
              a.get("sample_rate"))
        check("audio_channels", int(a.get("channels", 0)) >= 1,
              a.get("channels"))

        report["media"] = {
            "duration_seconds": duration,
            "width": width, "height": height, "fps": fps,
            "video_codec": v.get("codec_name"),
            "pixel_format": v.get("pix_fmt"),
            "audio_codec": a.get("codec_name"),
            "audio_sample_rate": a.get("sample_rate"),
            "audio_channels": a.get("channels"),
            "file_size_bytes": size,
            "sha256": sha256(video)
        }

        if captions:
            check("captions_file_exists", captions.is_file(), str(captions))
            if captions.is_file():
                cues, parse_errors = parse_srt(captions)
                check("captions_parse", not parse_errors,
                      {"cue_count": len(cues), "errors": parse_errors[:10]})
                check("captions_not_empty", len(cues) > 0, len(cues))

                previous_end = 0.0
                cue_errors = []
                for i, cue in enumerate(cues):
                    if cue["end"] <= cue["start"]:
                        cue_errors.append(f"Cue {cue['index']}: invalid duration")
                    if i and cue["start"] < previous_end - 0.02:
                        cue_errors.append(f"Cue {cue['index']}: overlap/out of order")
                    if cue["start"] < -0.01 or cue["end"] > duration + 0.5:
                        cue_errors.append(f"Cue {cue['index']}: outside video duration")
                    if len(cue["lines"]) > 2:
                        cue_errors.append(f"Cue {cue['index']}: more than 2 lines")
                    if any(len(line) > 48 for line in cue["lines"]):
                        cue_errors.append(f"Cue {cue['index']}: line exceeds 48 chars")
                    previous_end = max(previous_end, cue["end"])

                check("caption_timing_and_layout", not cue_errors,
                      {"errors": cue_errors[:20], "cue_count": len(cues)})
                report["captions_info"] = {
                    "cue_count": len(cues),
                    "sha256": sha256(captions),
                    "word_level_alignment": False
                }

        # These are diagnostics, not automatic rejection criteria.
        black = diagnostic(video, "blackdetect=d=0.5:pix_th=0.10", "black_frames")
        freeze = diagnostic(video, "freezedetect=n=-60dB:d=2", "freeze_frames")
        audio = audio_analysis(video)

        report["diagnostics"] = {
            "black_frames": black,
            "freeze_frames": freeze,
            "audio": audio
        }

        if black["return_code"] != 0:
            warnings.append("Black-frame diagnostic could not complete.")
        elif black["detected"]:
            warnings.append("Potential black intervals detected; review timestamps in FFmpeg log.")

        if freeze["return_code"] != 0:
            warnings.append("Freeze diagnostic could not complete.")
        elif freeze["detected"]:
            warnings.append("Static/frozen intervals detected. Expected with still-image scenes; review if unexpected.")

        if audio["return_code"] != 0:
            warnings.append("Audio diagnostic could not complete.")
        else:
            if audio["max_volume_db"] is None:
                warnings.append("Audio peak measurement unavailable.")
            elif audio["max_volume_db"] > 0:
                check("audio_not_clipping", False,
                      {"max_volume_db": audio["max_volume_db"]})
            else:
                check("audio_not_clipping", True,
                      {"max_volume_db": audio["max_volume_db"]})
            if audio["silence_intervals_detected"]:
                warnings.append(
                    f"{audio['silence_intervals_detected']} silence interval(s) detected; review in context."
                )

    except Exception as exc:
        failures.append({"check": "qa_execution", "passed": False,
                         "detail": str(exc)})

    report["failures"] = failures
    report["warnings"] = warnings
    report["checks"] = checks
    report["status"] = "RENDER_QA_PASS" if not failures else "RENDER_REJECTED"
    report["summary"] = {
        "checks_passed": sum(1 for x in checks if x["passed"]),
        "checks_failed": sum(1 for x in checks if not x["passed"]),
        "warnings": len(warnings)
    }

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = report_dir / f"{args.label}_{stamp}_qa_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(json.dumps({
        "status": report["status"],
        "summary": report["summary"],
        "report": str(report_path),
        "failures": failures,
        "warnings": warnings
    }, indent=2))

    return 0 if report["status"] == "RENDER_QA_PASS" else 2

if __name__ == "__main__":
    raise SystemExit(main())
