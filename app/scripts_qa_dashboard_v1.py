from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any


MAX_FILES = 500
SCRIPT_PATTERNS = (
    "production/runs/**/*script*.txt",
    "production/runs/**/*script*.md",
    "production/runs/**/*draft*.txt",
    "production/runs/**/*draft*.md",
    "production/runs/**/*script*.json",
)
QA_PATTERNS = (
    "production/runs/**/*qa*.json",
    "reports/**/*qa*.json",
    "reports/**/*fact*check*.json",
    "production/runs/**/*fact*check*.json",
)


def _scan(root: Path, patterns: tuple[str, ...]) -> list[Path]:
    found: dict[str, Path] = {}
    for pattern in patterns:
        try:
            for path in root.glob(pattern):
                if path.is_file():
                    found[str(path.resolve())] = path
        except OSError:
            continue
    return sorted(
        found.values(),
        key=lambda p: p.stat().st_mtime_ns,
        reverse=True,
    )[:MAX_FILES]


def _relative(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return "OUTSIDE_PROJECT_ROOT"


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None


def _walk_values(value: Any, parent: str = ""):
    if isinstance(value, dict):
        for key, child in value.items():
            name = str(key).lower()
            yield name, child
            yield from _walk_values(child, name)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_values(child, parent)


def _evidence_fields(path: Path) -> dict[str, str]:
    data = _read_json(path)
    if data is None:
        return {
            "report_readability": "UNREADABLE_OR_NOT_JSON",
            "overall_status": "UNKNOWN",
            "script_gate": "UNKNOWN",
            "fact_check_gate": "UNKNOWN",
        }

    values = list(_walk_values(data))
    result = {
        "report_readability": "READABLE",
        "overall_status": "UNKNOWN",
        "script_gate": "UNKNOWN",
        "fact_check_gate": "UNKNOWN",
    }

    for key, value in values:
        if not isinstance(value, (str, int, float, bool)):
            continue
        text = str(value).strip()
        if not text:
            continue

        if key in {"status", "overall_status", "result", "final_status"}:
            if result["overall_status"] == "UNKNOWN":
                result["overall_status"] = text
        if "script" in key and ("gate" in key or "qa" in key or "quality" in key):
            result["script_gate"] = text
        if ("fact" in key and ("gate" in key or "status" in key or "result" in key)):
            result["fact_check_gate"] = text

    return result


def _run_id(path: Path, root: Path) -> str:
    try:
        relative = path.resolve().relative_to(root.resolve())
    except ValueError:
        return "UNKNOWN"

    parts = relative.parts
    for index, part in enumerate(parts[:-1]):
        if part.lower() == "runs" and index + 1 < len(parts):
            return parts[index + 1]
    return "UNLINKED"


def build_scripts_qa_status(root: Path | str) -> dict[str, Any]:
    root = Path(root).resolve()
    scripts = _scan(root, SCRIPT_PATTERNS)
    reports = _scan(root, QA_PATTERNS)

    report_records = []
    for path in reports:
        record = {
            "file": _relative(path, root),
            "run_id": _run_id(path, root),
            **_evidence_fields(path),
        }
        report_records.append(record)

    report_by_run: dict[str, list[dict[str, str]]] = {}
    for report in report_records:
        report_by_run.setdefault(report["run_id"], []).append(report)

    script_records = []
    for path in scripts:
        run_id = _run_id(path, root)
        linked = report_by_run.get(run_id, []) if run_id != "UNLINKED" else []
        script_records.append({
            "file": _relative(path, root),
            "name": path.name,
            "run_id": run_id,
            "extension": path.suffix.lower() or "UNKNOWN",
            "size_bytes": path.stat().st_size,
            "qa_reports_linked": len(linked),
            "qa_evidence": "FOUND" if linked else "NOT_LINKED",
            "script_gate": (
                linked[0]["script_gate"] if linked else "UNKNOWN"
            ),
            "fact_check_gate": (
                linked[0]["fact_check_gate"] if linked else "UNKNOWN"
            ),
            "linked_reports": [item["file"] for item in linked],
        })

    gate_counts = Counter(item["script_gate"] for item in script_records)
    fact_counts = Counter(item["fact_check_gate"] for item in script_records)

    return {
        "mode": "READ_ONLY",
        "script_count": len(script_records),
        "qa_report_count": len(report_records),
        "scripts_with_linked_qa": sum(
            item["qa_reports_linked"] > 0 for item in script_records
        ),
        "scripts_without_linked_qa": sum(
            item["qa_reports_linked"] == 0 for item in script_records
        ),
        "script_gate_counts": dict(sorted(gate_counts.items())),
        "fact_check_gate_counts": dict(sorted(fact_counts.items())),
        "scripts": script_records,
        "qa_reports": report_records,
        "policy": (
            "Read-only discovery. A report is linked only when its run "
            "directory identifier matches. Presence does not imply PASS. "
            "Unlinked or missing evidence remains UNKNOWN."
        ),
    }