import argparse
import hashlib
import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOPIC = "us_paycheck_margin_001"
DRAFT_ID = "20261120_162717"

def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def probe_duration(path):
    exe = shutil.which("ffprobe")
    if not exe:
        raise RuntimeError("ffprobe_not_found")
    result = subprocess.run(
        [exe, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True
    )
    return float(result.stdout.strip())

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--topic-id", default=TOPIC)
    parser.add_argument("--draft-id", default=DRAFT_ID)
    args = parser.parse_args()

    draft = ROOT / "production" / "runs" / args.topic_id / "drafts" / args.draft_id
    if not draft.is_dir():
        raise SystemExit(f"Draft directory not found: {draft}")

    voice_dirs = sorted(draft.glob("voiceover_v1_*"),
                        key=lambda p: p.stat().st_mtime, reverse=True)
    visual_dirs = sorted(draft.glob("automated_visual_assets_v1_*"),
                         key=lambda p: p.stat().st_mtime, reverse=True)
    if not voice_dirs or not visual_dirs:
        raise SystemExit("Voiceover or visual manifest directory missing.")

    voice_path = voice_dirs[0] / "voiceover_manifest.json"
    visual_path = visual_dirs[0] / "asset_manifest.json"
    voice = read_json(voice_path)
    visual = read_json(visual_path)

    checks = []
    errors = []

    def record(name, passed, detail):
        checks.append({"check": name, "status": "PASS" if passed else "FAIL",
                       "detail": str(detail)})
        if not passed:
            errors.append(name)

    record("voiceover_manifest_status",
           voice.get("status") == "VOICEOVER_TECHNICAL_PASS",
           voice.get("status"))

    audio_results = {}
    for kind in ("long", "short"):
        item = (voice.get("audio") or {}).get(kind) or {}
        audio_path = Path(item.get("file", ""))
        exists = audio_path.is_file()
        record(f"{kind}_audio_exists", exists, audio_path)

        if not exists:
            continue

        actual_hash = sha256(audio_path)
        hash_ok = actual_hash == item.get("sha256")
        record(f"{kind}_audio_sha256", hash_ok,
               f"manifest={item.get('sha256')} actual={actual_hash}")

        try:
            actual_duration = probe_duration(audio_path)
            expected_duration = float(item.get("duration_seconds", 0))
            duration_ok = abs(actual_duration - expected_duration) <= 1.5
            record(f"{kind}_audio_duration", duration_ok,
                   f"manifest={expected_duration:.3f}s actual={actual_duration:.3f}s")
        except Exception as exc:
            actual_duration = None
            record(f"{kind}_audio_ffprobe", False, exc)

        source_script = Path(item.get("source_script", ""))
        source_exists = source_script.is_file()
        record(f"{kind}_source_script_exists", source_exists, source_script)

        source_hash_ok = (
            source_exists and
            sha256(source_script) == item.get("source_script_sha256")
        )
        record(f"{kind}_source_script_hash", source_hash_ok,
               item.get("source_script_sha256"))

        record(f"{kind}_technical_status",
               item.get("technical_status") == "PASS",
               item.get("technical_status"))
        record(f"{kind}_duration_status",
               item.get("duration_status") == "PASS",
               item.get("duration_status"))

        audio_results[kind] = {
            "file": str(audio_path),
            "sha256": actual_hash,
            "duration_seconds": actual_duration,
            "manifest_duration_seconds": item.get("duration_seconds"),
            "word_count": item.get("word_count"),
            "chunk_count": item.get("chunk_count"),
        }

    assets = visual.get("assets") or []
    counts = {}
    for asset in assets:
        category = asset.get("category", "unknown")
        status = asset.get("status", "missing")
        counts[f"{category}:{status}"] = counts.get(
            f"{category}:{status}", 0) + 1

    record("visual_gate_pass",
           visual.get("automated_visual_gate") == "PASS",
           visual.get("automated_visual_gate"))

    expected = {"long_scene": 8, "short_scene": 4, "thumbnail": 2}
    for category, expected_count in expected.items():
        matching = [a for a in assets if a.get("category") == category]
        count_ok = len(matching) == expected_count
        statuses_ok = all(
            a.get("status") == "AUTOMATED_TECHNICAL_PASS"
            for a in matching
        )
        record(f"visual_{category}_count", count_ok,
               f"expected={expected_count}, actual={len(matching)}")
        record(f"visual_{category}_statuses", statuses_ok,
               [a.get("status") for a in matching])

    record("production_approval_lock",
           voice.get("production_approved") is False,
           voice.get("production_approved"))
    record("render_authorization_lock",
           voice.get("render_authorized") is False,
           voice.get("render_authorized"))
    record("upload_authorization_lock",
           voice.get("upload_authorized") is False,
           voice.get("upload_authorized"))

    record("visual_manifest_topic",
           visual.get("topic_id") == args.topic_id,
           visual.get("topic_id"))

    passed = not errors
    report = {
        "verification_version": "1.0.0",
        "topic_id": args.topic_id,
        "draft_id": args.draft_id,
        "created_at": datetime.now().astimezone().isoformat(),
        "status": ("POST_VOICEOVER_VERIFICATION_PASS_RENDER_PENDING"
                   if passed else "POST_VOICEOVER_VERIFICATION_HOLD"),
        "checks_passed": sum(c["status"] == "PASS" for c in checks),
        "checks_total": len(checks),
        "errors": errors,
        "audio": audio_results,
        "visual_asset_counts": counts,
        "source_manifests": {
            "voiceover": str(voice_path),
            "visual": str(visual_path),
        },
        "production_approved": False,
        "render_authorized": False,
        "upload_authorized": False,
        "public_upload_authorized": False,
        "render_executed": False,
        "checks": checks,
    }

    out_dir = ROOT / "reports" / "post_voiceover_verification"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_path = out_dir / f"{args.topic_id}_{stamp}.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("\nPOST-VOICEOVER VERIFICATION 1.0.0")
    print("TOPIC:", args.topic_id)
    print("STATUS:", report["status"])
    print("CHECKS:", report["checks_passed"], "/", report["checks_total"])
    print("ERRORS:", errors)
    print("REPORT:", out_path)
    print("PRODUCTION APPROVED: False")
    print("RENDER AUTHORIZED: False")
    print("UPLOAD AUTHORIZED: False")
    return 0 if passed else 2

if __name__ == "__main__":
    raise SystemExit(main())
