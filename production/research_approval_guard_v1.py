from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECISIONS_FILE = ROOT / "data" / "research" / "youtube_universe_v33" / "research_review_decisions_v33.csv"


class ResearchApprovalError(RuntimeError):
    """Raised when a topic lacks one explicit canonical research approval."""


def read_research_decision(topic_id: str, decisions_file: Path = DECISIONS_FILE) -> dict:
    if not decisions_file.is_file():
        raise ResearchApprovalError("CANONICAL_RESEARCH_DECISION_FILE_MISSING")
    with decisions_file.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = set(reader.fieldnames or [])
        if not {"video_id", "research_decision"}.issubset(fields):
            raise ResearchApprovalError("CANONICAL_RESEARCH_DECISION_SCHEMA_INVALID")
        rows = list(reader)

    matches = [
        row for row in rows
        if str(row.get("video_id", "")).strip() == str(topic_id).strip()
    ]
    if len(matches) != 1:
        raise ResearchApprovalError(
            f"EXPECTED_EXACTLY_ONE_DECISION_FOUND_{len(matches)}"
        )

    row = matches[0]
    decision = str(row.get("research_decision", "")).strip().upper()
    if decision not in ("APPROVE", "APPROVE_RESEARCH"):
        raise ResearchApprovalError(
            f"RESEARCH_DECISION_NOT_APPROVED:{decision or 'EMPTY'}"
        )

    return {
        "video_id": str(topic_id).strip(),
        "research_decision": decision,
        "reviewer_notes": str(row.get("reviewer_notes", "")).strip(),
        "decided_at": str(row.get("decided_at", "")).strip(),
        "source_file": str(decisions_file),
    }


def require_research_approval(topic_id: str) -> dict:
    return read_research_decision(topic_id)
