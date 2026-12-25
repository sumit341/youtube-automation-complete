from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


POLICY = (
    "Read-only evidence inventory. Technical checks do not establish semantic "
    "relevance, artistic quality, copyright clearance, production approval, "
    "render authorization, or upload authorization."
)


def _inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


def _read_json(path: Path) -> tuple[dict, str]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(value, dict):
            return {}, "INVALID_JSON_SHAPE"
        return value, "READABLE"
    except Exception:
        return {}, "UNREADABLE"


def _resolve_manifest_path(value: str, root: Path) -> Path | None:
    if not value:
        return None
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        candidate = candidate.resolve()
    except OSError:
        return None
    return candidate if _inside(candidate, root) else None


def _asset_file(asset: dict, manifest_path: Path, root: Path) -> tuple:
    raw = asset.get("asset_path")
    if not isinstance(raw, str) or not raw.strip():
        return "UNKNOWN", None, None, None

    package = manifest_path.parent.resolve()
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = package / candidate

    try:
        candidate = candidate.resolve()
    except OSError:
        return "UNKNOWN", None, None, None

    if not _inside(candidate, root) or not _inside(candidate, package):
        return "UNSAFE_PATH", None, None, None

    if not candidate.is_file():
        return "MISSING", str(candidate.relative_to(root)), None, None

    try:
        size = candidate.stat().st_size
        if size <= 0:
            return "EMPTY", str(candidate.relative_to(root)), 0, None

        digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
        expected = str(asset.get("sha256") or "").lower()

        if not expected:
            integrity = "HASH_NOT_PROVIDED"
        elif digest.lower() != expected:
            integrity = "HASH_MISMATCH"
        else:
            integrity = "VERIFIED"

        image_info = {"format": "UNKNOWN", "width": None, "height": None,
                      "decode": "NOT_CHECKED"}
        try:
            from PIL import Image
            with Image.open(candidate) as image:
                image.verify()
            with Image.open(candidate) as image:
                image_info = {
                    "format": image.format or "UNKNOWN",
                    "width": image.width,
                    "height": image.height,
                    "decode": "PASS",
                }
        except ImportError:
            image_info["decode"] = "PILLOW_UNAVAILABLE"
        except Exception:
            image_info["decode"] = "FAIL"

        return integrity, str(candidate.relative_to(root)), size, image_info
    except Exception:
        return "READ_ERROR", str(candidate.relative_to(root)), None, None


def _authorization(manifest: dict, report: dict) -> dict:
    approval = manifest.get("approval")
    if not isinstance(approval, dict):
        approval = {}

    result = {}
    for key in (
        "production_approved",
        "render_authorized",
        "upload_authorized",
        "public_upload_authorized",
    ):
        manifest_has_value = key in approval or key in manifest
        manifest_value = approval[key] if key in approval else manifest.get(key)
        report_value = report.get(key)

        if not manifest_has_value or not isinstance(manifest_value, bool):
            result[key] = "UNKNOWN"
        elif manifest_value is False or report_value is False:
            result[key] = False
        elif manifest_value is True and report_value is True:
            result[key] = True
        else:
            result[key] = "UNKNOWN"

    return result


def _provenance(asset: dict) -> str:
    p = asset.get("provenance")
    if not isinstance(p, dict):
        return "UNKNOWN"
    return str(p.get("source_type") or "UNKNOWN")


def build_visuals_status(root: Path | str) -> dict:
    root = Path(root).resolve()
    production = root / "production"
    manifests = sorted(production.rglob("asset_manifest.json")) if production.exists() else []
    reports = sorted(production.rglob("automated_visual_gate_report.json")) if production.exists() else []

    report_map = {}
    report_rows = []
    for report_path in reports:
        report, readability = _read_json(report_path)
        linked = _resolve_manifest_path(str(report.get("manifest") or ""), root)
        if linked is None:
            adjacent = report_path.parent / "asset_manifest.json"
            linked = adjacent.resolve() if adjacent.is_file() and _inside(adjacent, root) else None
        if linked:
            report_map.setdefault(linked, []).append((report, report_path, readability))
        report_rows.append({
            "file": str(report_path.relative_to(root)),
            "readability": readability,
            "status": report.get("status", "UNKNOWN"),
            "manifest_linked": linked is not None,
        })

    packages = []
    all_assets = []
    category_counts = {}
    integrity_counts = {}
    gate_counts = {}

    for manifest_path in manifests:
        manifest, readability = _read_json(manifest_path)
        linked_reports = report_map.get(manifest_path.resolve(), [])
        report = linked_reports[-1][0] if linked_reports else {}
        report_path = linked_reports[-1][1] if linked_reports else None

        assets_raw = manifest.get("assets")
        if not isinstance(assets_raw, list):
            assets_raw = []

        assets = []
        for raw_asset in assets_raw:
            if not isinstance(raw_asset, dict):
                continue
            integrity, file_path, size, image = _asset_file(raw_asset, manifest_path, root)
            category = str(raw_asset.get("category") or "UNKNOWN")
            provenance = _provenance(raw_asset)
            row = {
                "asset_id": raw_asset.get("asset_id", "UNKNOWN"),
                "category": category,
                "asset_status": raw_asset.get("status", "UNKNOWN"),
                "file_integrity": integrity,
                "file": file_path or str(raw_asset.get("asset_path") or "UNKNOWN"),
                "size_bytes": size,
                "provenance": provenance,
                "image": image or {},
            }
            assets.append(row)
            all_assets.append(row)
            category_counts[category] = category_counts.get(category, 0) + 1
            integrity_counts[integrity] = integrity_counts.get(integrity, 0) + 1

        report_gate = str(report.get("status") or "UNKNOWN").upper()
        manifest_gate = str(manifest.get("automated_visual_gate") or "UNKNOWN").upper()

        if readability != "READABLE" or not assets:
            gate = "UNKNOWN"
        elif report_gate == "PASS" and manifest_gate == "PASS" and all(
            x["file_integrity"] == "VERIFIED" for x in assets
        ):
            gate = "PASS"
        elif report_gate in ("FAIL", "REJECT") or manifest_gate in ("FAIL", "REJECT"):
            gate = "FAIL"
        else:
            gate = "HOLD"

        gate_counts[gate] = gate_counts.get(gate, 0) + 1
        packages.append({
            "manifest": str(manifest_path.relative_to(root)),
            "report": str(report_path.relative_to(root)) if report_path else "NOT_LINKED",
            "readability": readability,
            "gate": gate,
            "asset_count": len(assets),
            "report_gate": report_gate,
            "manifest_gate": manifest_gate,
            "authorization": _authorization(manifest, report),
            "external_media_used": manifest.get("external_media_used", "UNKNOWN"),
            "generation_method": manifest.get("generation_method", "UNKNOWN"),
            "assets": assets,
        })

    packages.sort(key=lambda x: x["manifest"], reverse=True)
    verified = integrity_counts.get("VERIFIED", 0)
    total = len(all_assets)

    return {
        "package_count": len(packages),
        "report_count": len(report_rows),
        "asset_count": total,
        "verified_assets": verified,
        "unverified_assets": total - verified,
        "category_counts": category_counts,
        "integrity_counts": integrity_counts,
        "gate_counts": gate_counts,
        "packages": packages,
        "reports": report_rows,
        "policy": POLICY,
        "read_only": True,
    }
