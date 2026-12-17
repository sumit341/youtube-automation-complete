import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOPIC = "us_paycheck_margin_001"

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def main():
    reports_root = ROOT / "reports" / "phase2_runs"
    candidates = []

    for path in reports_root.glob("*/phase2_pipeline_report.json"):
        try:
            data = load(path)
            if data.get("topic_id") == TOPIC and data.get("status") == "HOLD_VOICEOVER":
                candidates.append((path, data))
        except Exception:
            continue

    if not candidates:
        raise SystemExit("No original HOLD_VOICEOVER report found. Nothing changed.")

    original_path, report = max(candidates, key=lambda x: x[0].stat().st_mtime)

    verification_files = sorted(
        (ROOT / "reports" / "post_voiceover_verification").glob(f"{TOPIC}_*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True
    )
    if not verification_files:
        raise SystemExit("Post-voiceover verification report not found.")

    verification_path = verification_files[0]
    verification = load(verification_path)

    if verification.get("status") != "POST_VOICEOVER_VERIFICATION_PASS_RENDER_PENDING":
        raise SystemExit("Latest verification is not PASS. Reconciliation blocked.")

    if verification.get("checks_passed") != verification.get("checks_total"):
        raise SystemExit("Verification check counts do not match.")

    required_stages = {
        "script_completeness_gate",
        "automated_fact_check",
        "script_qa",
        "visual_generation",
        "visual_originality_gate",
        "central_production_gate",
    }

    stages = report.get("stages") or []
    stage_map = {s.get("stage"): s for s in stages}

    missing = required_stages - set(stage_map)
    failed = [
        name for name in required_stages
        if name in stage_map and stage_map[name].get("status") != "PASS"
    ]
    if missing or failed:
        raise SystemExit(f"Upstream gates not all PASS. Missing={sorted(missing)}, failed={failed}")

    failures = report.get("failure_queue") or []
    if any(item.get("stage") != "voiceover_generation" for item in failures):
        raise SystemExit("Unexpected failure exists outside voiceover. Reconciliation blocked.")

    manifest_path = Path(
        verification.get("source_manifests", {}).get("voiceover", "")
    )
    if not manifest_path.is_file():
        raise SystemExit("Verified voiceover manifest path is missing.")

    voice = load(manifest_path)
    if voice.get("status") != "VOICEOVER_TECHNICAL_PASS":
        raise SystemExit("Voiceover manifest is not technically PASS.")

    if voice.get("topic_id") != TOPIC:
        raise SystemExit("Voiceover manifest topic mismatch.")

    for key in ("production_approved", "render_authorized", "upload_authorized"):
        if voice.get(key) is not False:
            raise SystemExit(f"Safety lock is not false: {key}")

    recovered = list(failures)
    report["previous_status"] = report.get("status")
    report["recovered_failures"] = recovered
    report["failure_queue"] = []
    report["voiceover_status"] = "VOICEOVER_TECHNICAL_PASS"
    report["voiceover_manifest"] = str(manifest_path)
    report["post_voiceover_verification"] = str(verification_path)
    report["status"] = "VOICEOVER_PASS_RENDER_PENDING"
    report["reconciled_at"] = datetime.now().astimezone().isoformat()

    report.setdefault("stages", []).append({
        "stage": "post_voiceover_reconciliation",
        "status": "PASS",
        "exit_code": 0,
        "verification_report": str(verification_path),
        "voiceover_manifest": str(manifest_path),
        "checks_passed": verification.get("checks_passed"),
        "checks_total": verification.get("checks_total"),
        "note": "Original failed attempt preserved in recovered_failures."
    })

    report["production_approved"] = False
    report["render_authorized"] = False
    report["upload_authorized"] = False
    report["public_upload_authorization"] = False

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = reports_root / f"{stamp}_post_voiceover_reconciled"
    out_dir.mkdir(parents=True, exist_ok=False)
    out_path = out_dir / "phase2_pipeline_report.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\nPHASE 2 VOICEOVER RECONCILIATION")
    print("ORIGINAL:", original_path)
    print("VERIFICATION:", verification_path)
    print("NEW REPORT:", out_path)
    print("STATUS:", report["status"])
    print("RECOVERED HISTORICAL FAILURES:", len(recovered))
    print("PRODUCTION APPROVED:", report["production_approved"])
    print("RENDER AUTHORIZED:", report["render_authorized"])
    print("UPLOAD AUTHORIZED:", report["upload_authorized"])

if __name__ == "__main__":
    main()
