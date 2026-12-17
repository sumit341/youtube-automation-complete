
from __future__ import annotations

import ast
import csv
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path.cwd().resolve()
FILES = [
    Path("app/phase2_workbench_v1.py"),
    Path("app/research_source_discovery_v1.py"),
    Path("production/research_to_script_v2.py"),
]
TEST_FILE = Path("tests/test_phase2_hardening.py")


def replace_function(path: Path, name: str, replacement: str) -> None:
    source = path.read_text(encoding="utf-8-sig")
    tree = ast.parse(source)
    node = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name), None)
    if node is None:
        raise RuntimeError(f"Function {name!r} not found in {path}")
    lines = source.splitlines(keepends=True)
    lines[node.lineno - 1:node.end_lineno] = [replacement.rstrip() + "\n\n"]
    updated = "".join(lines)
    ast.parse(updated)
    path.write_text(updated, encoding="utf-8", newline="")


def add_import(path: Path, import_line: str) -> None:
    source = path.read_text(encoding="utf-8-sig")
    if import_line in source:
        return
    lines = source.splitlines()
    last_import = max((i for i, line in enumerate(lines)
                       if line.startswith("import ") or line.startswith("from ")), default=-1)
    if last_import < 0:
        raise RuntimeError(f"Import block not found in {path}")
    lines.insert(last_import + 1, import_line)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")


def insert_before_function(path: Path, function_name: str, block: str) -> None:
    source = path.read_text(encoding="utf-8-sig")
    first_line = block.strip().splitlines()[0]
    if first_line in source:
        return
    tree = ast.parse(source)
    node = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == function_name), None)
    if node is None:
        raise RuntimeError(f"Anchor function {function_name!r} not found in {path}")
    lines = source.splitlines(keepends=True)
    lines.insert(node.lineno - 1, block.rstrip() + "\n\n")
    updated = "".join(lines)
    ast.parse(updated)
    path.write_text(updated, encoding="utf-8", newline="")


def backup_all(paths: list[Path]) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup = ROOT / "backups" / f"phase2_hardening_{stamp}"
    backup.mkdir(parents=True, exist_ok=False)
    for rel in paths:
        source = ROOT / rel
        if source.exists():
            target = backup / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    return backup


def patch_workbench() -> None:
    path = ROOT / "app/phase2_workbench_v1.py"
    add_import(path, "from urllib.parse import unquote, urlsplit")

    replace_function(path, "safe_video_id", r'''
def safe_video_id(value):
    value = str(value or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise ValueError("Invalid video ID.")
    return value
''')

    replace_function(path, "backup_file", r'''
def backup_file(path, root=None):
    if not path.exists():
        return None
    backup_root = Path(root).resolve() if root is not None else ROOT
    backup_dir = backup_root / "backups" / "phase2_workbench"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    destination = backup_dir / f"{path.stem}_{stamp}{path.suffix}"
    shutil.copy2(path, destination)
    return destination
''')

    replace_function(path, "normalize_locator", r'''
def normalize_locator(value):
    value = str(value or "").strip()
    if not value:
        return ""
    value = unquote(value)
    lower = value.lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/"):
        if lower.startswith(prefix):
            return value[len(prefix):].strip().rstrip("/.,;").lower()
    if lower.startswith("doi:"):
        return value[4:].strip().rstrip("/.,;").lower()
    parsed = urlsplit(value)
    if parsed.scheme.lower() in ("http", "https") and parsed.netloc:
        return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}{parsed.path.rstrip('/')}".lower()
    return value.rstrip("/.,;").lower()
''')

    replace_function(path, "import_discovered", r'''
def import_discovered(root, video_id):
    video_id = safe_video_id(video_id)
    root = Path(root).resolve()
    workspace_root = (root / "data/research/youtube_universe_v33/research_workspace_v33").resolve()
    workspace = (workspace_root / video_id).resolve()
    if workspace_root not in workspace.parents:
        raise ValueError("Workspace path escapes the research workspace.")

    discovered_path = workspace / "discovered_sources.csv"
    sources_path = workspace / "sources.csv"
    discovered, discovered_fields = read_csv(discovered_path)
    if len(discovered_fields) != len(set(discovered_fields)):
        raise ValueError("Discovered CSV contains duplicate header columns.")
    if any(None in row for row in discovered):
        raise ValueError("Discovered CSV contains rows wider than its header.")
    missing = DISCOVERED_REQUIRED - set(discovered_fields)
    if missing:
        raise ValueError(f"Discovered CSV missing columns: {sorted(missing)}")

    existing, fields = read_csv(sources_path)
    if len(fields) != len(set(fields)):
        raise ValueError("Sources CSV contains duplicate header columns.")
    if any(None in row for row in existing):
        raise ValueError("Sources CSV contains rows wider than its header.")
    original_fields = list(fields)
    for field in SOURCE_FIELDS + DISCOVERY_METADATA_FIELDS:
        if field not in fields:
            fields.append(field)
    schema_changed = fields != original_fields

    discovered_ids = [str(x.get("source_id", "")).strip() for x in discovered]
    if any(not x for x in discovered_ids):
        raise ValueError("Discovered file contains blank source IDs.")
    if len(discovered_ids) != len(set(discovered_ids)):
        raise ValueError("Discovered file contains duplicate source IDs.")

    existing_ids = {str(x.get("source_id", "")).strip() for x in existing}
    existing_locators = {normalize_locator(x.get("url_or_doi")) for x in existing
                         if normalize_locator(x.get("url_or_doi"))}
    added = skipped = 0

    for row in discovered:
        source_id = str(row.get("source_id", "")).strip()
        locator = normalize_locator(row.get("url_or_doi"))
        if not str(row.get("title", "")).strip() or not locator:
            raise ValueError(f"Incomplete discovered source: {source_id}")
        if source_id in existing_ids or locator in existing_locators:
            skipped += 1
            continue

        record = {field: "" for field in fields}
        for field in fields:
            if field in row:
                record[field] = str(row.get(field, "") or "").strip()
        record["source_review_status"] = "DISCOVERED"
        record["notes"] = (
            "Imported from source discovery. Not independently reviewed. "
            + str(row.get("notes", "") or "").strip()
        ).strip()
        existing.append(record)
        existing_ids.add(source_id)
        existing_locators.add(locator)
        added += 1

    if added or schema_changed:
        backup_file(sources_path, root=root)
        write_csv_atomic(sources_path, existing, fields)

    return {
        "video_id": video_id, "discovered_rows": len(discovered),
        "imported": added, "skipped_duplicates": skipped,
        "source_file": str(sources_path), "review_status": "DISCOVERED",
        "research_approval": "UNCHANGED", "production_approval": False,
        "upload_authorized": False,
    }
''')

    replace_function(path, "review_source", r'''
def review_source(root, video_id, source_id, decision, notes, confirm):
    video_id = safe_video_id(video_id)
    source_id = str(source_id or "").strip()
    decision = str(decision or "").strip().upper()
    notes = str(notes or "").strip()

    if not source_id:
        raise ValueError("Source ID is required.")
    if decision not in ("REVIEWED", "REJECTED", "PENDING"):
        raise ValueError("Decision must be REVIEWED, REJECTED or PENDING.")
    if decision in ("REVIEWED", "REJECTED") and not confirm:
        raise ValueError("Explicit --confirm is required for this decision.")
    if decision in ("REVIEWED", "REJECTED") and len(notes) < 10:
        raise ValueError("Provide meaningful reviewer notes (at least 10 characters).")

    root = Path(root).resolve()
    workspace_root = (root / "data/research/youtube_universe_v33/research_workspace_v33").resolve()
    workspace = (workspace_root / video_id).resolve()
    if workspace_root not in workspace.parents:
        raise ValueError("Workspace path escapes the research workspace.")
    path = workspace / "sources.csv"
    rows, fields = read_csv(path)
    if len(fields) != len(set(fields)) or any(None in row for row in rows):
        raise ValueError("Sources CSV has a malformed header or row width.")
    if "source_review_status" not in fields:
        raise ValueError("Source CSV has no review status column.")

    matches = [row for row in rows if str(row.get("source_id", "")).strip() == source_id]
    if len(matches) != 1:
        raise ValueError(f"Expected one source row; found {len(matches)}.")
    row = matches[0]
    old_status = str(row.get("source_review_status", "")).strip().upper()

    if old_status == "REVIEWED" and decision != "REVIEWED":
        raise ValueError("Refusing to downgrade an already reviewed source.")
    if old_status == "REJECTED" and decision == "PENDING":
        raise ValueError("A rejected source cannot be silently returned to PENDING.")

    backup_file(path, root=root)
    row["source_review_status"] = decision
    old_notes = str(row.get("notes", "") or "").strip()
    if notes:
        row["notes"] = (old_notes + " | REVIEWER: " + notes).strip(" |")
    write_csv_atomic(path, rows, fields)

    return {
        "video_id": video_id, "source_id": source_id,
        "previous_status": old_status, "new_status": decision,
        "reviewer_notes_saved": bool(notes), "research_approval": "UNCHANGED",
        "production_approval": False, "upload_authorized": False,
    }
''')


def patch_discovery() -> None:
    path = ROOT / "app/research_source_discovery_v1.py"
    add_import(path, "import shutil")
    add_import(path, "import re")

    insert_before_function(path, "normalize_doi", r'''
def safe_video_id(value: Any) -> str:
    value = clean(value)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise ValueError("Invalid video ID.")
    return value
''')

    replace_function(path, "normalize_doi", r'''
def normalize_doi(value: Any) -> str:
    raw = clean(value)
    if not raw:
        return ""
    lower = raw.lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/"):
        if lower.startswith(prefix):
            return raw[len(prefix):].strip().rstrip("/.,;").lower()
    if lower.startswith("doi:"):
        return raw[4:].strip().rstrip("/.,;").lower()
    return raw.strip().rstrip("/").lower()
''')

    insert_before_function(path, "save_results", r'''
def write_csv_atomic(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".phase2tmp")
    with temp.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)
''')

    replace_function(path, "save_results", r'''
def save_results(video_id: str, query: str, rows: list[dict]) -> Path:
    video_id = safe_video_id(video_id)
    workspace_root = WORKSPACES.resolve()
    workspace = (workspace_root / video_id).resolve()
    if workspace_root not in workspace.parents:
        raise ValueError("Workspace path escapes the research workspace.")
    workspace.mkdir(parents=True, exist_ok=True)

    output = workspace / "discovered_sources.csv"
    existing = []
    existing_fields = []
    if output.exists():
        with output.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            existing_fields = list(reader.fieldnames or [])
            if not existing_fields:
                raise ValueError("Existing discovered_sources.csv has no header.")
            if len(existing_fields) != len(set(existing_fields)):
                raise ValueError("Existing discovered_sources.csv has duplicate header columns.")
            existing = list(reader)
            if any(None in row for row in existing):
                raise ValueError("Existing discovered_sources.csv has rows wider than its header; refusing data-loss rewrite.")

    fields = list(dict.fromkeys(existing_fields + FIELDS))
    schema_changed = fields != existing_fields
    existing_keys = set()
    for old in existing:
        key = normalize_doi(old.get("url_or_doi")) or clean(old.get("provider_id")).lower()
        if key:
            existing_keys.add(key)

    now = datetime.now(timezone.utc).isoformat()
    today = datetime.now(timezone.utc).date().isoformat()
    added = []
    changed_existing = False

    for row in rows:
        locator = clean(row.get("url_or_doi"))
        key = normalize_doi(locator) or clean(row.get("provider_id")).lower()
        title = clean(row.get("title"))
        if not key or not locator or not title:
            continue

        if key in existing_keys:
            for old in existing:
                old_key = normalize_doi(old.get("url_or_doi")) or clean(old.get("provider_id")).lower()
                if old_key == key:
                    for field in ("abstract", "author", "organization", "provider_id"):
                        if not clean(old.get(field)) and clean(row.get(field)):
                            old[field] = clean(row.get(field))
                            changed_existing = True
                    providers = set(filter(None, (clean(old.get("provider")) + ";" + clean(row.get("provider"))).split(";")))
                    merged = "; ".join(sorted(x.strip() for x in providers if x.strip()))
                    if merged != clean(old.get("provider")):
                        old["provider"] = merged
                        changed_existing = True
                    break
            continue

        added.append({
            "source_id": stable_id(key), "title": title,
            "author": clean(row.get("author")),
            "organization": clean(row.get("organization")),
            "published_date": clean(row.get("published_date")),
            "source_type": clean(row.get("source_type")),
            "url_or_doi": locator, "accessed_date": today,
            "source_review_status": "DISCOVERED",
            "notes": "Automatically discovered; not independently reviewed.",
            "provider": clean(row.get("provider")),
            "provider_id": clean(row.get("provider_id")),
            "abstract": clean(row.get("abstract")),
            "discovery_query": query, "discovered_at": now,
        })
        existing_keys.add(key)

    if added or changed_existing or schema_changed or not output.exists():
        if output.exists():
            backup_dir = ROOT / "backups" / "phase2_discovery"
            backup_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            shutil.copy2(output, backup_dir / f"discovered_sources_{stamp}.csv")
        write_csv_atomic(output, existing + added, fields)
    return output
''')

    # Ensure the CLI validates the ID before any network calls.
    source = path.read_text(encoding="utf-8-sig")
    marker = '    video_id = clean(args.video_id)\n    query = clean(args.query)\n'
    replacement = '    video_id = safe_video_id(args.video_id)\n    query = clean(args.query)\n'
    if marker not in source:
        raise RuntimeError("Could not locate discovery CLI validation block.")
    source = source.replace(marker, replacement, 1)
    ast.parse(source)
    path.write_text(source, encoding="utf-8", newline="")


def patch_gate() -> None:
    path = ROOT / "production/research_to_script_v2.py"
    add_import(path, "from collections import Counter")

    replace_function(path, "duplicate_ids", r'''
def duplicate_ids(rows, field):
    values = [clean(row.get(field)) for row in rows]
    counts = Counter(value for value in values if value)
    duplicates = sorted(value for value, count in counts.items() if count > 1)
    blanks = sum(not value for value in values)
    return duplicates, blanks
''')

    replace_function(path, "valid_locator", r'''
def valid_locator(value):
    value = clean(value)
    if not value:
        return False
    if re.fullmatch(r"10\.\d{4,9}/\S+", value, flags=re.IGNORECASE):
        return True
    if value.lower().startswith("doi:"):
        return bool(re.fullmatch(r"10\.\d{4,9}/\S+", value[4:].strip(), flags=re.IGNORECASE))
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)
''')

    insert_before_function(path, "audit", r'''
def extract_doi(value):
    value = clean(value)
    match = re.search(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", value, flags=re.IGNORECASE)
    if not match:
        return ""
    return match.group(0).rstrip(".,;:)]}").lower()


def locator_matches_source(evidence_locator, source_locator):
    evidence_locator = clean(evidence_locator)
    source_locator = clean(source_locator)
    if not evidence_locator or not source_locator:
        return False
    evidence_doi = extract_doi(evidence_locator)
    source_doi = extract_doi(source_locator)
    if evidence_doi and source_doi:
        return evidence_doi == source_doi
    if evidence_doi and not source_doi:
        return False
    if source_doi and not evidence_doi:
        # A different URL cannot be proven to identify the DOI-linked source.
        return False
    evidence_url = urlparse(evidence_locator)
    source_url = urlparse(source_locator)
    if evidence_url.scheme not in ("http", "https") or source_url.scheme not in ("http", "https"):
        return evidence_locator.casefold() == source_locator.casefold()
    evidence_key = (evidence_url.scheme.lower(), evidence_url.netloc.lower(), evidence_url.path.rstrip("/"), evidence_url.query)
    source_key = (source_url.scheme.lower(), source_url.netloc.lower(), source_url.path.rstrip("/"), source_url.query)
    return evidence_key == source_key
''')

    source = path.read_text(encoding="utf-8-sig")
    marker = "def audit(video_id):\n    workspace = WORKSPACES / video_id\n"
    replacement = (
        "def audit(video_id):\n"
        "    video_id = clean(video_id)\n"
        "    if not re.fullmatch(r\"[A-Za-z0-9_-]{1,128}\", video_id):\n"
        "        raise ValueError(\"Invalid video ID.\")\n"
        "    workspace = WORKSPACES / video_id\n"
    )
    if marker not in source:
        raise RuntimeError("Could not locate audit() workspace initialization.")
    source = source.replace(marker, replacement, 1)

    marker2 = '''            if not valid_locator(item.get("source_locator")):
                errors.append(f"REVIEWED_EVIDENCE_LOCATOR_INVALID:{evidence_id}")

            source = source_map.get(source_id)
            if source and clean(source.get("source_review_status")).upper() != "REVIEWED":
                errors.append(f"REVIEWED_EVIDENCE_SOURCE_NOT_REVIEWED:{evidence_id}")
'''
    replacement2 = '''            if not valid_locator(item.get("source_locator")):
                errors.append(f"REVIEWED_EVIDENCE_LOCATOR_INVALID:{evidence_id}")

            source = source_map.get(source_id)
            if source and clean(source.get("source_review_status")).upper() != "REVIEWED":
                errors.append(f"REVIEWED_EVIDENCE_SOURCE_NOT_REVIEWED:{evidence_id}")
            elif source and valid_locator(item.get("source_locator")):
                if not locator_matches_source(item.get("source_locator"), source.get("url_or_doi")):
                    errors.append(f"EVIDENCE_LOCATOR_SOURCE_MISMATCH:{evidence_id}:{source_id}")
'''
    if marker2 not in source:
        raise RuntimeError("Could not locate reviewed evidence validation block.")
    source = source.replace(marker2, replacement2, 1)
    ast.parse(source)
    path.write_text(source, encoding="utf-8", newline="")


def create_tests() -> None:
    path = ROOT / TEST_FILE
    content = r'''import csv
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import phase2_workbench_v1 as workbench
from app import research_source_discovery_v1 as discovery
from production import research_to_script_v2 as gate


class Phase2HardeningTests(unittest.TestCase):
    def write_csv(self, path, fields, rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def read_csv(self, path):
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    def test_discovery_rejects_path_traversal_video_id(self):
        with self.assertRaises(ValueError):
            discovery.safe_video_id("../outside")

    def test_discovery_preserves_legacy_columns_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace_root = root / "workspaces"
            target = workspace_root / "VID1" / "discovered_sources.csv"
            self.write_csv(target,
                ["source_id", "title", "url_or_doi", "custom_legacy_field"],
                [{"source_id": "OLD1", "title": "Legacy source",
                  "url_or_doi": "https://doi.org/10.1000/legacy",
                  "custom_legacy_field": "keep-me"}])
            rows = [{
                "title": "New paper", "author": "Author A",
                "organization": "Journal", "published_date": "2025",
                "source_type": "journal-article",
                "url_or_doi": "https://doi.org/10.1000/new",
                "provider": "OpenAlex", "provider_id": "W123",
                "abstract": "Abstract text",
            }]
            with mock.patch.object(discovery, "WORKSPACES", workspace_root), \
                 mock.patch.object(discovery, "ROOT", root):
                discovery.save_results("VID1", "test query", rows)
                discovery.save_results("VID1", "test query", rows)
            records = self.read_csv(target)
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0]["custom_legacy_field"], "keep-me")
            self.assertEqual(records[1]["source_review_status"], "DISCOVERED")
            self.assertEqual(records[1]["abstract"], "Abstract text")

    def test_doi_url_and_bare_doi_normalize_equally(self):
        self.assertEqual(discovery.normalize_doi("https://doi.org/10.1234/ABC"),
                         discovery.normalize_doi("doi:10.1234/abc"))

    def test_rejected_source_cannot_return_to_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / "data/research/youtube_universe_v33/research_workspace_v33/VID1"
            self.write_csv(workspace / "sources.csv",
                ["source_id", "title", "url_or_doi", "source_review_status", "notes"],
                [{"source_id": "S1", "title": "Rejected source",
                  "url_or_doi": "https://doi.org/10.1000/rejected",
                  "source_review_status": "REJECTED", "notes": "Rejected after checking."}])
            with self.assertRaises(ValueError):
                workbench.review_source(root, "VID1", "S1", "PENDING", "Return to pending", False)

    def test_locator_match_detects_conflicting_dois(self):
        self.assertFalse(gate.locator_matches_source(
            "https://doi.org/10.1000/other", "https://doi.org/10.1000/source"))

    def test_locator_match_accepts_same_doi(self):
        self.assertTrue(gate.locator_matches_source(
            "doi:10.1000/source", "https://doi.org/10.1000/SOURCE"))

    def test_gate_holds_when_evidence_locator_doi_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace_root = root / "workspaces"
            workspace = workspace_root / "VID1"
            decisions = root / "decisions.csv"
            self.write_csv(workspace / "sources.csv",
                ["source_id", "title", "url_or_doi", "source_review_status"],
                [{"source_id": "S1", "title": "Reviewed source",
                  "url_or_doi": "https://doi.org/10.1000/source",
                  "source_review_status": "REVIEWED"}])
            self.write_csv(workspace / "claims.csv",
                ["claim_id", "claim_text", "claim_status", "limitations"],
                [{"claim_id": "C1", "claim_text": "A test claim.",
                  "claim_status": "SUPPORTED", "limitations": "Test limitation."}])
            self.write_csv(workspace / "evidence.csv",
                ["evidence_id", "claim_id", "source_id", "evidence_relation",
                 "evidence_summary", "source_locator", "review_status"],
                [{"evidence_id": "E1", "claim_id": "C1", "source_id": "S1",
                  "evidence_relation": "SUPPORTS", "evidence_summary": "Supports claim.",
                  "source_locator": "https://doi.org/10.1000/different",
                  "review_status": "REVIEWED"}])
            self.write_csv(decisions, ["video_id", "research_decision"],
                           [{"video_id": "VID1", "research_decision": "APPROVE"}])
            with mock.patch.object(gate, "WORKSPACES", workspace_root), \
                 mock.patch.object(gate, "DECISIONS_FILE", decisions):
                report = gate.audit("VID1")
            self.assertIn("EVIDENCE_LOCATOR_SOURCE_MISMATCH:E1:S1", report["errors"])
            self.assertEqual(report["overall_status"], "HOLD")


if __name__ == "__main__":
    unittest.main()
'''
    if path.exists():
        raise RuntimeError(f"{path} already exists; refusing to overwrite it.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="")


def restore_backup(backup: Path) -> None:
    for rel in FILES:
        saved = backup / rel
        target = ROOT / rel
        if saved.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(saved, target)
    new_test = ROOT / TEST_FILE
    if new_test.exists() and not (backup / TEST_FILE).exists():
        new_test.unlink()


def main() -> int:
    missing = [str(p) for p in FILES if not (ROOT / p).is_file()]
    if missing:
        print("STOP: Required files missing:", ", ".join(missing))
        return 2
    if (ROOT / TEST_FILE).exists():
        print(f"STOP: {TEST_FILE} already exists. No files changed.")
        return 2

    backup = backup_all(FILES + [TEST_FILE])
    print("BACKUP_CREATED=", backup)
    try:
        patch_workbench()
        patch_discovery()
        patch_gate()
        create_tests()

        import py_compile
        for rel in FILES + [TEST_FILE]:
            py_compile.compile(str(ROOT / rel), doraise=True)
        print("COMPILE=PASS")

        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--import-mode=importlib", "tests"],
            cwd=ROOT, text=True,
        )
        if result.returncode:
            restore_backup(backup)
            print("TESTS=FAIL; source files restored from backup:", backup)
            return result.returncode
        print("TESTS=PASS")

        gate_result = subprocess.run(
            [sys.executable, "production/research_to_script_v2.py", "--video-id", "E1irX9cDX8U"],
            cwd=ROOT, text=True,
        )
        if gate_result.returncode != 2:
            restore_backup(backup)
            print("PILOT_GATE_EXPECTED_HOLD=FAIL; source files restored:", backup)
            return 3
        print("PILOT_GATE_EXPECTED_HOLD=PASS")

        pilot_sources = ROOT / "data/research/youtube_universe_v33/research_workspace_v33/E1irX9cDX8U/sources.csv"
        with pilot_sources.open("r", encoding="utf-8-sig", newline="") as handle:
            pilot_rows = list(csv.DictReader(handle))
        counts = {}
        for row in pilot_rows:
            status = (row.get("source_review_status") or "").strip().upper()
            counts[status] = counts.get(status, 0) + 1
        if counts.get("DISCOVERED", 0) != 17 or counts.get("REVIEWED", 0) != 6:
            restore_backup(backup)
            print("PILOT_SOURCE_STATUS_PRESERVATION=FAIL", counts)
            print("Source files restored:", backup)
            return 4

        decision_file = ROOT / "data/research/youtube_universe_v33/research_review_decisions_v33.csv"
        with decision_file.open("r", encoding="utf-8-sig", newline="") as handle:
            decision_rows = [r for r in csv.DictReader(handle)
                             if (r.get("video_id") or "").strip() == "E1irX9cDX8U"]
        if len(decision_rows) != 1 or (decision_rows[0].get("research_decision") or "").strip().upper() != "PENDING":
            restore_backup(backup)
            print("PILOT_DECISION_PRESERVATION=FAIL")
            print("Source files restored:", backup)
            return 5

        reports = sorted((ROOT / "production/runs/E1irX9cDX8U").glob("research_gate_v2_*.json"),
                         key=lambda x: x.stat().st_mtime)
        if not reports:
            restore_backup(backup)
            print("PILOT_GATE_REPORT_MISSING")
            return 6
        report_data = json.loads(reports[-1].read_text(encoding="utf-8"))
        safety = report_data.get("safety", {})
        if (report_data.get("overall_status") != "HOLD"
                or safety.get("production_approved") is not False
                or safety.get("youtube_upload_authorized") is not False):
            restore_backup(backup)
            print("PILOT_SAFETY_ASSERTIONS=FAIL")
            return 7

        import yaml
        config = yaml.safe_load((ROOT / "config/channel.yaml").read_text(encoding="utf-8"))
        if ("target_minutes" in config["content"]["long_video"]
                or config["content"]["short_video"].get("target_seconds") != 45):
            restore_backup(backup)
            print("CHANNEL_CONFIG_ACCEPTANCE=FAIL")
            return 8

        print("PILOT_SOURCE_STATUS_PRESERVATION=PASS", counts)
        print("PILOT_DECISION_PRESERVATION=PASS (PENDING)")
        print("PILOT_PRODUCTION_AND_UPLOAD_SAFETY=PASS")
        print("CHANNEL_CONFIG_ACCEPTANCE=PASS")
        print("PHASE2_HARDENING_PATCH=PASS")
        print("BACKUP=", backup)
        return 0
    except Exception as exc:
        restore_backup(backup)
        print("PATCH_OR_VALIDATION_ERROR:", repr(exc))
        print("Source files restored from backup:", backup)
        return 9


if __name__ == "__main__":
    raise SystemExit(main())
