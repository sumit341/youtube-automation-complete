from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import traceback
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TOPIC_ID = "E1irX9cDX8U"
SCRIPT_QA_VERSION = "1.3"
DECISIONS_FILE = ROOT / "data" / "research" / "youtube_universe_v33" / "research_review_decisions_v33.csv"
TOPIC_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,128}$")



def canonical_research_decision(topic_id):
    """Return one canonical human decision; ambiguity and missing rows fail closed."""
    if not DECISIONS_FILE.is_file():
        return "HOLD", "CANONICAL_RESEARCH_DECISION_FILE_MISSING"
    with DECISIONS_FILE.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    matches = [
        row for row in rows
        if str(row.get("video_id", "")).strip() == topic_id
    ]
    if len(matches) != 1:
        return "HOLD", f"EXPECTED_EXACTLY_ONE_DECISION_FOUND_{len(matches)}"
    decision = str(matches[0].get("research_decision", "")).strip().upper()
    if decision not in ("APPROVE", "APPROVE_RESEARCH"):
        return "HOLD", f"RESEARCH_DECISION_NOT_APPROVED:{decision or 'EMPTY'}"
    return "APPROVED", decision


def classify_generation_failure(topic_id, failure_report):
    """Return a fail-closed, structured result for bounded generator exhaustion."""
    if not isinstance(failure_report, dict):
        return None
    if failure_report.get("video_id") != topic_id:
        return None
    if failure_report.get("status") != "NEEDS_REGENERATION":
        return None
    try:
        word_count = int(failure_report.get("long_script_word_count", 0))
        attempts = int(failure_report.get("generation_attempts", 0))
        minimum = int(failure_report.get("minimum_words", 900))
        maximum = int(failure_report.get("maximum_words", 1200))
    except (TypeError, ValueError):
        return None
    if word_count < 0 or attempts < 1 or minimum < 1 or maximum < minimum:
        return None
    return {
        "status": "GENERATION_RETRIES_EXHAUSTED",
        "reason": str(failure_report.get("reason") or "LONG_SCRIPT_COMPLETENESS_RANGE_NOT_MET"),
        "long_script_word_count": word_count,
        "minimum_words": minimum,
        "maximum_words": maximum,
        "generation_attempts": attempts,
        "max_regeneration_attempts": max(0, attempts - 1),
        "production_approved": False,
        "render_authorized": False,
        "upload_authorized": False,
        "public_upload_authorized": False,
    }


def validate_topic_id(topic_id):
    if not isinstance(topic_id, str) or not TOPIC_ID_PATTERN.fullmatch(topic_id):
        raise ValueError("Invalid topic ID. Use 1-128 letters, numbers, underscores, or hyphens.")
    return topic_id


def read_json(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8-sig"))


def latest_draft(topic_id):
    base = ROOT / "production" / "runs" / topic_id / "drafts"
    manifests = list(base.glob("*/draft_manifest.json"))
    if not manifests:
        raise FileNotFoundError(f"No draft manifest under {base}")
    return max(manifests, key=lambda p: p.stat().st_mtime).parent.resolve()


def execute_stage(name, command, log_dir):
    log_path = log_dir / f"{name}.log"
    started = datetime.now().astimezone().isoformat()
    with log_path.open("w", encoding="utf-8") as handle:
        result = subprocess.run(
            command,
            cwd=ROOT,
            stdout=handle,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
        )
    return {
        "stage": name,
        "command": [str(x) for x in command],
        "exit_code": result.returncode,
        "status": "PASS" if result.returncode == 0 else "FAIL",
        "started_at": started,
        "finished_at": datetime.now().astimezone().isoformat(),
        "log": str(log_path.relative_to(ROOT)),
    }


def evaluate_reports(topic_id, draft, fact, qa, completeness):
    problems = []

    if fact.get("report_version") != "2.4":
        problems.append("FACT_REPORT_VERSION_INVALID")
    if fact.get("status") != "PASS":
        problems.append("FACT_CHECK_NOT_PASS")
    if fact.get("topic_id") != topic_id:
        problems.append("FACT_CHECK_TOPIC_MISMATCH")
    if Path(str(fact.get("draft_directory", ""))).resolve() != draft:
        problems.append("FACT_CHECK_DRAFT_MISMATCH")
    if int(fact.get("blocker_count", len(fact.get("blockers", [])))) != 0:
        problems.append("FACT_CHECK_HAS_BLOCKERS")

    if qa.get("qa_version") != SCRIPT_QA_VERSION:
        problems.append("SCRIPT_QA_VERSION_INVALID")
    if qa.get("status") != "PASS":
        problems.append("SCRIPT_QA_NOT_PASS")
    if qa.get("topic_id") != topic_id:
        problems.append("SCRIPT_QA_TOPIC_MISMATCH")
    if Path(str(qa.get("draft_directory", ""))).resolve() != draft:
        problems.append("SCRIPT_QA_DRAFT_MISMATCH")
    if int(qa.get("passed_checks", 0)) != int(qa.get("total_checks", -1)):
        problems.append("SCRIPT_QA_CHECKS_INCOMPLETE")

    if completeness.get("gate_version") != "1.1":
        problems.append("SCRIPT_COMPLETENESS_VERSION_INVALID")
    if completeness.get("video_id") != topic_id:
        problems.append("SCRIPT_COMPLETENESS_TOPIC_MISMATCH")
    if Path(str(completeness.get("draft_directory", ""))).resolve() != draft:
        problems.append("SCRIPT_COMPLETENESS_DRAFT_MISMATCH")
    if completeness.get("status") != "PASS":
        problems.append("SCRIPT_COMPLETENESS_NOT_PASS")
    try:
        long_words = int(completeness.get("word_count", 0))
        long_min = int(completeness.get("minimum_words", 900))
        long_max = int(completeness.get("maximum_words", 1200))
        short_words = int(completeness.get("short_word_count", 0))
        short_min = int(completeness.get("short_minimum_words", 85))
        short_max = int(completeness.get("short_maximum_words", 110))
        if not long_min <= long_words <= long_max:
            problems.append("LONG_SCRIPT_WORD_COUNT_OUT_OF_RANGE")
        if not short_min <= short_words <= short_max:
            problems.append("SHORT_SCRIPT_WORD_COUNT_OUT_OF_RANGE")
    except (TypeError, ValueError):
        problems.append("SCRIPT_COMPLETENESS_WORD_COUNTS_INVALID")

    completeness_safety = completeness.get("safety") or {}
    for key in ("production_approved", "render_authorized", "upload_authorized", "public_upload_authorized"):
        if completeness_safety.get(key) is not False:
            problems.append("COMPLETENESS_SAFETY_LOCK_NOT_FALSE:" + key)

    safety = qa.get("safety") or {}
    for key in ("production_approved", "render_authorized", "upload_authorized"):
        if safety.get(key) is not False:
            problems.append("SAFETY_LOCK_NOT_FALSE:" + key)

    return problems


def self_test():
    test_topic = DEFAULT_TOPIC_ID
    draft = (ROOT / "production" / "runs" / test_topic / "drafts" / "test").resolve()
    fact = {
        "report_version": "2.4", "status": "PASS",
        "topic_id": test_topic, "draft_directory": str(draft),
        "blockers": [],
    }
    completeness = {
        "gate_version": "1.1", "video_id": test_topic,
        "draft_directory": str(draft), "status": "PASS",
        "word_count": 1000, "minimum_words": 900, "maximum_words": 1200,
        "short_word_count": 95, "short_minimum_words": 85, "short_maximum_words": 110,
        "safety": {
            "production_approved": False, "render_authorized": False,
            "upload_authorized": False, "public_upload_authorized": False,
        },
    }
    qa = {
        "qa_version": SCRIPT_QA_VERSION, "status": "PASS",
        "topic_id": test_topic, "draft_directory": str(draft),
        "passed_checks": 23, "total_checks": 23,
        "safety": {
            "production_approved": False,
            "render_authorized": False,
            "upload_authorized": False,
        },
    }
    assert evaluate_reports(test_topic, draft, fact, qa, completeness) == []

    bad_qa = dict(qa)
    bad_qa["safety"] = dict(qa["safety"], upload_authorized=True)
    assert any("SAFETY_LOCK" in x for x in evaluate_reports(test_topic, draft, fact, bad_qa, completeness))

    bad_fact = dict(fact, status="HOLD")
    assert "FACT_CHECK_NOT_PASS" in evaluate_reports(test_topic, draft, bad_fact, qa, completeness)
    bad_completeness = dict(completeness, status="NEEDS_REGENERATION", word_count=295)
    assert "SCRIPT_COMPLETENESS_NOT_PASS" in evaluate_reports(
        test_topic, draft, fact, qa, bad_completeness
    )
    assert "LONG_SCRIPT_WORD_COUNT_OUT_OF_RANGE" in evaluate_reports(
        test_topic, draft, fact, qa, bad_completeness
    )

    bad_qa2 = dict(qa, topic_id="WRONG_TOPIC")
    assert "SCRIPT_QA_TOPIC_MISMATCH" in evaluate_reports(test_topic, draft, fact, bad_qa2, completeness)

    generation_failure = classify_generation_failure(test_topic, {
        "video_id": test_topic,
        "status": "NEEDS_REGENERATION",
        "reason": "LONG_SCRIPT_COMPLETENESS_RANGE_NOT_MET",
        "long_script_word_count": 295,
        "minimum_words": 900,
        "maximum_words": 1200,
        "generation_attempts": 3,
    })
    assert generation_failure is not None
    assert generation_failure["status"] == "GENERATION_RETRIES_EXHAUSTED"
    assert generation_failure["long_script_word_count"] == 295
    assert generation_failure["production_approved"] is False
    assert classify_generation_failure("OTHER_TOPIC", {
        "video_id": test_topic, "status": "NEEDS_REGENERATION",
        "long_script_word_count": 295, "generation_attempts": 3,
    }) is None
    assert classify_generation_failure(test_topic, {
        "video_id": test_topic, "status": "NEEDS_REGENERATION",
        "long_script_word_count": -1, "generation_attempts": 3,
    }) is None

    old_version_qa = dict(qa, qa_version="1.2")
    assert "SCRIPT_QA_VERSION_INVALID" in evaluate_reports(test_topic, draft, fact, old_version_qa, completeness)

    bad_fact_topic = dict(fact, topic_id="DIFFERENT_TOPIC")
    assert "FACT_CHECK_TOPIC_MISMATCH" in evaluate_reports(test_topic, draft, bad_fact_topic, qa, completeness)

    try:
        validate_topic_id("../escape")
    except ValueError:
        pass
    else:
        raise AssertionError("Path traversal topic ID was not rejected")

    print("[PASS] Phase 2 pipeline self-tests: 8 scenarios")
    return 0


def run(topic_id, authorize_render=False, execute_gemini=False, offline_pilot_draft=False, execute_edge_tts=False, reuse_existing_draft=False):
    validate_topic_id(topic_id)
    if execute_gemini and offline_pilot_draft:
        raise ValueError("Choose either Gemini generation or the offline pilot template, not both.")
    if reuse_existing_draft and (execute_gemini or offline_pilot_draft):
        raise ValueError("Existing-draft reuse cannot be combined with draft generation.")
    if offline_pilot_draft and topic_id != DEFAULT_TOPIC_ID:
        raise ValueError("Offline pilot template is only available for the configured pilot topic.")
    try:
        draft = latest_draft(topic_id)
    except FileNotFoundError:
        draft = ROOT / "production" / "runs" / topic_id / "drafts" / "PENDING_GEMINI"
    stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S_%f")
    report_dir = ROOT / "reports" / "phase2_runs" / stamp
    log_dir = report_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=False)

    report = {
        "pipeline_version": "1.3.0",
        "topic_id": topic_id,
        "draft_directory": str(draft),
        "started_at": datetime.now().astimezone().isoformat(),
        "stages": [],
        "status": "RUNNING",
        "production_approved": False,
        "render_authorized": False,
        "upload_authorized": False,
        "public_upload_authorization": False,
        "capabilities": {
            "deterministic_fact_traceability": True,
            "script_quality_checks": True,
            "gemini_topic_based_draft_generation": True,
            "automatic_script_regeneration": False,
            "offline_pilot_template_available": True,
            "edge_tts_requires_explicit_authorization": True,
            "bounded_generation_retries_within_authorized_request": True,
            "semantic_truth_verification": False,
            "independent_source_appraisal": False,
        },
        "limitations": [
            "A deterministic PASS does not independently prove scientific truth.",
            "Gemini performs up to three completeness attempts only inside one explicitly authorized API run.",
            "The offline controlled template is pilot-specific and is not a general-purpose generator for new topics.",
            "Microsoft Edge TTS is an external network service and is skipped unless --execute-edge-tts is supplied.",
            "Source authenticity and semantic appraisal require independent verification.",
            "Visual assets, originality and voiceover run after script gates; rendering requires --authorize-render and upload remains disabled.",
        ],
    }

    try:
        decision_status, decision_detail = canonical_research_decision(topic_id)
        report["research_decision_status"] = decision_status
        report["research_decision_detail"] = decision_detail
        if decision_status != "APPROVED":
            report["status"] = "HOLD_RESEARCH_APPROVAL"
            report["failure_queue"] = [{
                "stage": "research_approval_preflight",
                "reason": decision_detail,
                "action": "WAIT_FOR_EXPLICIT_HUMAN_RESEARCH_APPROVAL",
            }]
            report["stages"].append({
                "stage": "research_approval_preflight",
                "status": "BLOCKED",
                "exit_code": None,
                "detail": decision_detail,
            })
            return 2

        if not execute_gemini and not offline_pilot_draft and not reuse_existing_draft:
            report["status"] = "HOLD_GENERATION_NOT_AUTHORIZED"
            report["failure_queue"] = [{
                "stage": "draft_generation",
                "reason": "NO_GENERATION_MODE_SELECTED",
                "action": "USE_OFFLINE_PILOT_TEMPLATE_OR_EXPLICITLY_AUTHORIZE_GEMINI",
            }]
            report["stages"].append({
                "stage": "draft_generation",
                "status": "SKIPPED_NO_GENERATION_MODE_SELECTED",
                "exit_code": None,
            })
            return 2

        python = sys.executable
        stages = []
        if not reuse_existing_draft:
            if offline_pilot_draft:
                generator_stage = ("offline_pilot_draft_generation", [
                    python, str(ROOT / "production" / "draft_generator_v2.py"),
                    "--topic-id", topic_id,
                ])
            else:
                generator_stage = ("gemini_draft_generation", [
                    python, str(ROOT / "production" / "gemini_draft_generator_v1.py"),
                    "--topic-id", topic_id, "--execute-gemini",
                ])
            stages.append(generator_stage)

        stages.extend([
            ("script_completeness_gate", [
                python, str(ROOT / "production" / "script_completeness_gate_v1.py"),
                "--topic-id", topic_id,
            ]),
            ("automated_fact_check", [
                python, str(ROOT / "production" / "automated_fact_check_v2.py"),
                "--topic-id", topic_id,
            ]),
            ("script_qa", [
                python, str(ROOT / "production" / "script_qa_v1.py"),
                "--topic-id", topic_id,
            ]),
        ])

        for name, command in stages:
            stage = execute_stage(name, command, log_dir)
            report["stages"].append(stage)
            if name in ("gemini_draft_generation", "offline_pilot_draft_generation") and stage["status"] == "PASS":
                draft = latest_draft(topic_id)
                report["draft_directory"] = str(draft)
            if stage["status"] != "PASS":
                if name == "script_completeness_gate":
                    completeness_path = draft / "script_completeness_gate_v1_report.json"
                    completeness_report = read_json(completeness_path) if completeness_path.is_file() else {}
                    report["status"] = "HOLD_SCRIPT_COMPLETENESS"
                    report["script_completeness_report"] = str(completeness_path)
                    report["script_completeness_status"] = completeness_report.get("status", "MISSING")
                    report["failure_queue"] = [{
                        "stage": name,
                        "reason": completeness_report.get("regeneration", {}).get("reason", "COMPLETENESS_GATE_FAILED"),
                        "log": stage["log"],
                    }]
                    break

                generation_failure = None
                if name == "gemini_draft_generation":
                    failure_report_path = (
                        ROOT / "production" / "runs" / topic_id
                        / "script_generation_failure_v1_report.json"
                    )
                    if failure_report_path.is_file():
                        try:
                            generation_failure = classify_generation_failure(
                                topic_id, read_json(failure_report_path)
                            )
                        except (OSError, ValueError, TypeError):
                            generation_failure = None

                if generation_failure:
                    report["status"] = "GENERATION_RETRIES_EXHAUSTED"
                    report["generation_failure_report"] = str(failure_report_path)
                    report["generation_failure"] = generation_failure
                    report["failure_queue"] = [{
                        "stage": name,
                        "reason": generation_failure["reason"],
                        "action": "GENERATION_RETRIES_EXHAUSTED_NO_AUTOMATIC_RETRY_SCHEDULED_REVIEW_BEFORE_A_NEW_EXPLICIT_RUN",
                        "long_script_word_count": generation_failure["long_script_word_count"],
                        "required_words": [
                            generation_failure["minimum_words"],
                            generation_failure["maximum_words"],
                        ],
                        "generation_attempts": generation_failure["generation_attempts"],
                        "log": stage["log"],
                    }]
                else:
                    report["status"] = "FAILED_STOPPED"
                    report["failure_queue"] = [{
                        "stage": name,
                        "reason": "PROCESS_EXIT_NONZERO",
                        "log": stage["log"],
                    }]
                break
        else:
            completeness_path = draft / "script_completeness_gate_v1_report.json"
            fact_path = draft / "automated_fact_check_v2_report.json"
            qa_path = draft / "script_qa_report.json"
            completeness = read_json(completeness_path)
            fact = read_json(fact_path)
            qa = read_json(qa_path)
            problems = evaluate_reports(topic_id, draft, fact, qa, completeness)

            report["script_completeness_report"] = str(completeness_path)
            report["script_completeness_status"] = completeness.get("status")
            report["long_script_words"] = completeness.get("word_count")
            report["short_script_words"] = completeness.get("short_word_count")
            report["fact_check_report"] = str(fact_path)
            report["script_qa_report"] = str(qa_path)
            report["fact_check_status"] = fact.get("status")
            report["script_qa_status"] = qa.get("status")
            report["failed_identity_and_safety_checks"] = problems

            if problems:
                report["status"] = "HOLD"
                report["failure_queue"] = [
                    {"reason": problem, "action": "REVIEW_AND_FIX_THEN_RERUN"}
                    for problem in problems
                ]
            else:
                # Visual generation starts only after both script gates pass.
                visual_engine = ROOT / "production" / "automated_visual_engine_v1.py"
                visual_stage = execute_stage(
                    "visual_generation",
                    [python, str(visual_engine), "--topic-id", topic_id],
                    log_dir,
                )
                report["stages"].append(visual_stage)

                if visual_stage["status"] != "PASS":
                    report["status"] = "HOLD_VISUAL_GENERATION_FAILED"
                    report["failure_queue"] = [{
                        "stage": "visual_generation",
                        "reason": "PROCESS_EXIT_NONZERO",
                        "log": visual_stage["log"],
                    }]
                else:
                    packages = sorted(
                        draft.glob("automated_visual_assets_v1_*"),
                        key=lambda item: item.stat().st_mtime,
                        reverse=True,
                    )
                    manifest_path = (
                        packages[0] / "asset_manifest.json"
                        if packages else None
                    )
                    if not manifest_path or not manifest_path.is_file():
                        report["status"] = "HOLD_VISUAL_MANIFEST_MISSING"
                        report["failure_queue"] = [{
                            "stage": "visual_generation",
                            "reason": "ASSET_MANIFEST_NOT_FOUND",
                        }]
                    else:
                        originality_gate = ROOT / "production" / "premium_originality_gate_v1_3.py"
                        originality_stage = execute_stage(
                            "visual_originality_gate",
                            [
                                python, str(originality_gate),
                                "--draft", str(draft),
                                "--manifest", str(manifest_path),
                                "--runs-root", str(ROOT / "production" / "runs"),
                            ],
                            log_dir,
                        )
                        report["stages"].append(originality_stage)
                        gate_report_path = draft / "premium_originality_gate_v1_3_report.json"
                        gate_report = (
                            read_json(gate_report_path)
                            if gate_report_path.is_file() else {}
                        )
                        report["visual_manifest"] = str(manifest_path)
                        report["visual_originality_report"] = str(gate_report_path)
                        report["visual_originality_status"] = gate_report.get("status")
                        report["visual_asset_count"] = gate_report.get("asset_count", 0)

                        if (
                            originality_stage["status"] == "PASS"
                            and gate_report.get("status") == "PASS_ORIGINALITY_GATE"
                            and gate_report.get("topic_id_match") is True
                        ):
                            central_stage = execute_stage(
                                "central_production_gate",
                                [
                                    python,
                                    str(ROOT / "production" / "central_production_gate_v1.py"),
                                    "--topic-id", topic_id,
                                    "--draft", str(draft),
                                ],
                                log_dir,
                            )
                            report["stages"].append(central_stage)
                            central_report_path = draft / "central_production_gate_v1_report.json"
                            central_report = (
                                read_json(central_report_path)
                                if central_report_path.is_file() else {}
                            )
                            report["central_production_gate_report"] = str(central_report_path)
                            report["central_production_gate_status"] = central_report.get("status")

                            if (
                                central_stage["status"] != "PASS"
                                or central_report.get("status") != "PASS_TO_RENDER"
                            ):
                                report["status"] = "HOLD_CENTRAL_PRODUCTION_GATE"
                                report["failure_queue"] = [{
                                    "stage": "central_production_gate",
                                    "reason": "CENTRAL_PRODUCTION_GATE_NOT_PASS",
                                    "gate_status": central_report.get("status"),
                                    "log": central_stage["log"],
                                }]
                            else:
                                report["status"] = "VISUAL_ORIGINALITY_GATES_PASS_RENDER_PENDING"
                                report["failure_queue"] = []
                                report["script_report"] = str(draft / "draft_manifest.json")

                                # Persist the passing state before voiceover reads it.
                                interim_path = report_dir / "phase2_pipeline_report.json"
                                interim_path.write_text(
                                    json.dumps(report, indent=2, ensure_ascii=False),
                                    encoding="utf-8",
                                )
                                if not execute_edge_tts:
                                    report["status"] = "HOLD_VOICEOVER_NOT_AUTHORIZED"
                                    report["voiceover_status"] = "SKIPPED_EXTERNAL_TTS_NOT_AUTHORIZED"
                                    report["stages"].append({
                                        "stage": "voiceover_generation",
                                        "status": "SKIPPED_AWAITING_EXPLICIT_EDGE_TTS_AUTHORIZATION",
                                        "exit_code": None,
                                    })
                                    report["failure_queue"] = [{
                                        "stage": "voiceover_generation",
                                        "reason": "EXPLICIT_EDGE_TTS_AUTHORIZATION_REQUIRED",
                                        "action": "RERUN_WITH_EXECUTE_EDGE_TTS_AFTER_ACCEPTING_EXTERNAL_TTS_SERVICE",
                                    }]
                                else:
                                    voiceover_stage = execute_stage(
                                        "voiceover_generation",
                                        [
                                            python,
                                            str(ROOT / "production" / "automated_voiceover_engine_v1.py"),
                                            "--topic-id", topic_id,
                                            "--execute-edge-tts",
                                        ],
                                        log_dir,
                                    )
                                    report["stages"].append(voiceover_stage)
                                    voiceover_reports = sorted(
                                        draft.glob("voiceover_v1_*/voiceover_manifest.json"),
                                        key=lambda p: p.stat().st_mtime,
                                        reverse=True,
                                    )
                                    voiceover_manifest = (
                                        read_json(voiceover_reports[0])
                                        if voiceover_reports else {}
                                    )
                                    report["voiceover_manifest"] = (
                                        str(voiceover_reports[0]) if voiceover_reports else None
                                    )
                                    report["voiceover_status"] = voiceover_manifest.get("status")
                                    if (
                                        voiceover_stage["status"] == "PASS"
                                        and voiceover_manifest.get("status") == "VOICEOVER_TECHNICAL_PASS"
                                    ):
                                        report["status"] = "VOICEOVER_PASS_RENDER_PENDING"
                                        if authorize_render:
                                            report["render_authorized"] = True
                                            interim_path.write_text(
                                                json.dumps(report, indent=2, ensure_ascii=False),
                                                encoding="utf-8",
                                            )
                                            render_stage = execute_stage(
                                                "video_rendering",
                                                [
                                                    python,
                                                    str(ROOT / "production" / "video_renderer_v1.py"),
                                                    "--topic-id", topic_id,
                                                    "--authorize-render",
                                                ],
                                                log_dir,
                                            )
                                            report["stages"].append(render_stage)
                                            if render_stage["status"] == "PASS":
                                                report["status"] = "RENDER_COMPLETE_NOT_UPLOADED"
                                                render_manifests = sorted(
                                                    draft.glob("render_v1_*/render_manifest.json"),
                                                    key=lambda p: p.stat().st_mtime,
                                                    reverse=True,
                                                )
                                                report["render_manifest"] = (
                                                    str(render_manifests[0]) if render_manifests else None
                                                )
                                            else:
                                                report["status"] = "HOLD_RENDER"
                                                report["failure_queue"] = [{
                                                    "stage": "video_rendering",
                                                    "reason": "RENDER_PROCESS_FAILED",
                                                    "log": render_stage["log"],
                                                }]
                                        else:
                                            report["render_status"] = "PENDING_EXPLICIT_AUTHORIZATION"
                                            report["stages"].append({
                                                "stage": "video_rendering",
                                                "status": "SKIPPED_AWAITING_EXPLICIT_AUTHORIZATION",
                                                "exit_code": None,
                                            })
                                    else:
                                        report["status"] = "HOLD_VOICEOVER"
                                        report["failure_queue"] = [{
                                            "stage": "voiceover_generation",
                                            "reason": "VOICEOVER_NOT_TECHNICAL_PASS",
                                            "log": voiceover_stage["log"],
                                        }]
                        else:
                            report["status"] = "HOLD_VISUAL_ORIGINALITY"
                            report["failure_queue"] = [{
                                "stage": "visual_originality_gate",
                                "reason": "ORIGINALITY_GATE_NOT_PASS",
                                "gate_status": gate_report.get("status"),
                                "report": str(gate_report_path),
                            }]

                # Visual PASS is still not production approval or render/upload permission.
                report["production_approved"] = False
                report["render_authorized"] = False
                report["render_authorized"] = bool(
                    authorize_render
                    and report.get("voiceover_status") == "VOICEOVER_TECHNICAL_PASS"
                )
                report["upload_authorized"] = False
                report["public_upload_authorization"] = False

    except Exception as exc:
        report["status"] = "FAILED_STOPPED"
        report["error"] = f"{type(exc).__name__}: {exc}"
        report["traceback"] = traceback.format_exc()

    finally:
        report["finished_at"] = datetime.now().astimezone().isoformat()
        report_path = report_dir / "phase2_pipeline_report.json"
        report_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print("\n" + "=" * 65)
        print("PHASE 2 INTEGRATED PIPELINE")
        print("STATUS:", report["status"])
        print("TOPIC:", topic_id)
        print("DRAFT:", draft)
        print("REPORT:", report_path)
        print("PRODUCTION APPROVED:", report["production_approved"])
        print("RENDER AUTHORIZED:", report["render_authorized"])
        print("UPLOAD AUTHORIZED:", report["upload_authorized"])
        print("=" * 65)

    return 0 if report["status"] in ("VOICEOVER_PASS_RENDER_PENDING", "RENDER_COMPLETE_NOT_UPLOADED") else 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--topic-id", default=DEFAULT_TOPIC_ID)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--reuse-existing-draft", action="store_true", help="Reuse the latest existing draft without generating or overwriting it.")
    generation = parser.add_mutually_exclusive_group()
    generation.add_argument(
        "--execute-gemini",
        action="store_true",
        help="Explicitly authorize Gemini API generation and possible provider usage.",
    )
    generation.add_argument(
        "--offline-pilot-draft",
        action="store_true",
        help="Use the hand-authored offline template for pilot E1irX9cDX8U only; no generation API is called.",
    )
    parser.add_argument(
        "--execute-edge-tts",
        action="store_true",
        help="Explicitly authorize the external Microsoft Edge TTS service; no API key is required.",
    )
    parser.add_argument(
        "--authorize-render",
        action="store_true",
        help="Explicitly authorize local MP4 assembly after all automated gates pass.",
    )
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    return run(
        args.topic_id,
        authorize_render=args.authorize_render,
        execute_gemini=args.execute_gemini,
        offline_pilot_draft=args.offline_pilot_draft,
        execute_edge_tts=args.execute_edge_tts,
        reuse_existing_draft=args.reuse_existing_draft,
    )


if __name__ == "__main__":
    raise SystemExit(main())
