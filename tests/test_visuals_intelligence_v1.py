import hashlib
import json
from pathlib import Path

from app.visuals_intelligence_v1 import build_visuals_status


def make_package(root: Path, *, valid_hash=True):
    package = root / "production" / "runs" / "demo" / "visuals"
    assets_dir = package / "assets"
    assets_dir.mkdir(parents=True)
    image = assets_dir / "scene.jpg"
    image.write_bytes(b"test-image-data")
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    manifest = {
        "automated_visual_gate": "PASS",
        "generation_method": "local_procedural_original",
        "external_media_used": False,
        "approval": {
            "production_approved": False,
            "render_authorized": False,
            "upload_authorized": False,
            "public_upload_authorized": False,
        },
        "assets": [{
            "asset_id": "LONG_L01",
            "category": "long_scene",
            "status": "AUTOMATED_TECHNICAL_PASS",
            "asset_path": "assets/scene.jpg",
            "sha256": digest if valid_hash else "bad-hash",
            "provenance": {"source_type": "local_procedural_original"},
        }],
    }
    manifest_path = package / "asset_manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    report_path = package / "automated_visual_gate_report.json"
    report_path.write_text(json.dumps({
        "status": "PASS",
        "manifest": str(manifest_path),
        "production_approved": False,
        "render_authorized": False,
        "upload_authorized": False,
    }), encoding="utf-8")
    return package


def test_valid_package_is_technical_pass_but_not_authorized(tmp_path):
    make_package(tmp_path)
    result = build_visuals_status(tmp_path)
    assert result["package_count"] == 1
    assert result["asset_count"] == 1
    assert result["packages"][0]["gate"] == "PASS"
    assert result["packages"][0]["authorization"]["render_authorized"] is False
    assert result["read_only"] is True


def test_hash_mismatch_holds_package(tmp_path):
    make_package(tmp_path, valid_hash=False)
    result = build_visuals_status(tmp_path)
    assert result["packages"][0]["gate"] == "HOLD"
    assert result["integrity_counts"]["HASH_MISMATCH"] == 1


def test_missing_asset_holds_package(tmp_path):
    package = make_package(tmp_path)
    (package / "assets" / "scene.jpg").unlink()
    result = build_visuals_status(tmp_path)
    assert result["packages"][0]["gate"] == "HOLD"
    assert result["integrity_counts"]["MISSING"] == 1


def test_empty_asset_is_not_pass(tmp_path):
    package = make_package(tmp_path)
    (package / "assets" / "scene.jpg").write_bytes(b"")
    result = build_visuals_status(tmp_path)
    assert result["packages"][0]["gate"] == "HOLD"
    assert result["integrity_counts"]["EMPTY"] == 1


def test_unknown_authorization_is_not_true(tmp_path):
    package = make_package(tmp_path)
    manifest_path = package / "asset_manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data.pop("approval")
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    result = build_visuals_status(tmp_path)
    assert result["packages"][0]["authorization"]["upload_authorized"] == "UNKNOWN"


def test_no_visual_data_returns_empty_inventory(tmp_path):
    result = build_visuals_status(tmp_path)
    assert result["package_count"] == 0
    assert result["asset_count"] == 0
    assert result["read_only"] is True


def test_unsafe_asset_path_is_rejected(tmp_path):
    package = make_package(tmp_path)
    manifest_path = package / "asset_manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["assets"][0]["asset_path"] = "../../../../outside.jpg"
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    result = build_visuals_status(tmp_path)
    assert result["packages"][0]["assets"][0]["file_integrity"] == "UNSAFE_PATH"
    assert result["packages"][0]["gate"] == "HOLD"
