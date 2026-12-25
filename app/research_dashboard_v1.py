from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


FILES = {
    "ranking": "latest_candidate_ranking_v33.csv",
    "approved": "latest_approved_topics_v33.csv",
    "human": "latest_human_review_audit_v33.csv",
    "workbench": "latest_research_workbench_queue_v33.csv",
    "decisions": "research_review_decisions_v33.csv",
    "packages": "latest_research_package_queue_v33.csv",
    "final": "latest_final_audit_v33.csv",
    "report": "latest_master_dashboard_report_v33.json",
}

def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            return [
                {str(k).strip(): (v or "").strip()
                 for k, v in row.items() if k is not None}
                for row in csv.DictReader(stream)
            ]
    except (OSError, UnicodeError, csv.Error):
        return []

def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        return value if isinstance(value, dict) else {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}

def _index(rows: list[dict[str, str]]) -> tuple[dict[str, dict[str, str]], list[str]]:
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        key = row.get("video_id", "").strip()
        if key:
            grouped.setdefault(key, []).append(row)

    duplicates = sorted(key for key, values in grouped.items() if len(values) > 1)
    # Never silently choose one of multiple conflicting records.
    indexed = {key: values[0] for key, values in grouped.items()
               if len(values) == 1}
    return indexed, duplicates

def _counts(rows: list[dict[str, str]], field: str) -> dict[str, int]:
    values = Counter((row.get(field) or "NOT_RECORDED").strip()
                     or "NOT_RECORDED" for row in rows)
    return dict(sorted(values.items()))

def _age_days(path: Path) -> int | None:
    try:
        modified = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        return max(0, (datetime.now(timezone.utc) - modified).days)
    except OSError:
        return None

def _status(index: dict[str, dict[str, str]], key: str, field: str) -> str:
    row = index.get(key)
    return (row or {}).get(field, "NOT_RECORDED") or "NOT_RECORDED"

def build_research_status(root: Path | str) -> dict[str, Any]:
    root = Path(root).resolve()
    directory = root / "data" / "research" / "youtube_universe_v33"
    paths = {name: directory / filename for name, filename in FILES.items()}

    raw = {
        name: _read_csv(path)
        for name, path in paths.items()
        if name != "report"
    }
    report = _read_json(paths["report"])

    indexes: dict[str, dict[str, dict[str, str]]] = {}
    duplicates: dict[str, list[str]] = {}
    for name, rows in raw.items():
        indexes[name], duplicates[name] = _index(rows)

    ranking = raw["ranking"]
    ranking_index = indexes["ranking"]
    human_index = indexes["human"]
    workbench_index = indexes["workbench"]
    decision_index = indexes["decisions"]
    package_index = indexes["packages"]
    final_index = indexes["final"]

    reconciliation = []
    missing = {
        "human_review": [],
        "workbench": [],
        "research_decision": [],
        "package": [],
        "final_audit": [],
    }

    for candidate in ranking:
        video_id = candidate.get("video_id", "").strip()
        if not video_id:
            continue

        fields = {
            "video_id": video_id,
            "title": candidate.get("title", "UNKNOWN"),
            "ranking_status": candidate.get("ranking_status", "NOT_RECORDED"),
            "relevance_score": candidate.get("relevance_score", "NOT_RECORDED"),
            "content_quality_status": candidate.get(
                "content_quality_status", "NOT_EVALUATED"
            ),
            "human_decision": _status(human_index, video_id, "decision"),
            "topic_decision": _status(workbench_index, video_id, "topic_decision"),
            "research_gate": _status(workbench_index, video_id, "research_gate"),
            "research_decision": _status(
                decision_index, video_id, "research_decision"
            ),
            "package_status": _status(package_index, video_id, "package_status"),
            "production_approval": _status(
                final_index, video_id, "production_approval"
            ),
            "final_audit_status": _status(
                final_index, video_id, "final_audit_status"
            ),
        }

        for source, value in (
            ("human_review", fields["human_decision"]),
            ("workbench", fields["topic_decision"]),
            ("research_decision", fields["research_decision"]),
            ("package", fields["package_status"]),
            ("final_audit", fields["production_approval"]),
        ):
            if value == "NOT_RECORDED":
                missing[source].append(video_id)

        reconciliation.append(fields)

    ranking_ids = {
        row.get("video_id", "").strip()
        for row in ranking if row.get("video_id", "").strip()
    }
    orphan_decisions = sorted(
        key for key in indexes["decisions"] if key not in ranking_ids
    )

    source_files = {}
    for name, path in paths.items():
        age = _age_days(path) if path.is_file() else None
        source_files[name] = {
            "path": str(path.relative_to(root)),
            "exists": path.is_file(),
            "rows": len(raw.get(name, [])) if name != "report" else None,
            "age_days": age,
            "freshness": (
                "MISSING" if age is None and not path.is_file()
                else "STALE" if age is not None and age > 7
                else "RECENT"
            ),
        }

    report_age = source_files["report"]["age_days"]
    report_freshness = source_files["report"]["freshness"]

    return {
        "module": "research_intelligence_v1",
        "mode": "READ_ONLY",
        "candidate_count": len(ranking),
        "approved_topic_file_rows": len(raw["approved"]),
        "reconciliation_count": len(reconciliation),
        "counts": {
            "human_decisions": _counts(raw["human"], "decision"),
            "topic_decisions": _counts(raw["workbench"], "topic_decision"),
            "research_gates": _counts(raw["workbench"], "research_gate"),
            "research_decisions": _counts(raw["decisions"], "research_decision"),
            "package_statuses": _counts(raw["packages"], "package_status"),
            "production_approvals": _counts(raw["final"], "production_approval"),
            "content_quality": _counts(raw["ranking"], "content_quality_status"),
        },
        "reconciliation": reconciliation,
        "integrity": {
            "duplicate_ids": duplicates,
            "missing_linked_records": missing,
            "orphan_research_decision_ids": orphan_decisions,
            "ranking_ids_without_unique_record": sorted(
                key for key in ranking_ids if key not in ranking_index
            ),
        },
        "sources": source_files,
        "report": {
            "generated_at": report.get("generated_at", "UNKNOWN"),
            "kpis": report.get("kpis", {}),
            "age_days": report_age,
            "freshness": report_freshness,
        },
        "policy": (
            "Read-only. Missing evidence is NOT_RECORDED. "
            "Duplicate IDs are excluded from joins. "
            "Research approval does not imply production approval."
        ),
    }