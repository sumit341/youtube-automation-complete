from __future__ import annotations

import csv
import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(os.environ.get("YOUTUBE_AUTOMATION_ROOT", Path(__file__).resolve().parents[1]))
HOST = "127.0.0.1"
PORT = int(os.environ.get("YOUTUBE_DASHBOARD_PORT", "8765"))
MAX_SCAN = 250

HTML = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>The Success Paradoxs — Automation Control Room</title><style>
:root{color-scheme:dark;--bg:#0a1020;--panel:#111d32;--panel2:#172640;--line:#293b59;--muted:#9eafc9;--txt:#eef4ff;--accent:#79b8ff;--ok:#63d6a3;--warn:#ffd08a;--bad:#ff8e9b}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 15% 0%,#1b3152 0,transparent 42%),var(--bg);color:var(--txt);font:14px/1.5 system-ui,Segoe UI,sans-serif}main{max-width:1450px;margin:auto;padding:26px 20px 60px}.head{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}h1{font-size:clamp(24px,4vw,36px);margin:0}.muted,small{color:var(--muted)}.pill{border:1px solid var(--line);border-radius:30px;padding:6px 11px;color:var(--ok);font-size:11px;letter-spacing:.05em}.nav{display:flex;gap:8px;flex-wrap:wrap;margin:24px 0 18px}.nav button,.refresh{background:#203b61;color:var(--txt);border:1px solid #36547c;border-radius:9px;padding:9px 13px;cursor:pointer}.nav button.active{background:#2d5b91;border-color:var(--accent)}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:13px;margin:15px 0}.card,.panel{background:linear-gradient(145deg,var(--panel2),var(--panel));border:1px solid var(--line);border-radius:15px;padding:16px;min-width:0}.k{color:var(--muted);font-size:12px}.v{font-size:24px;font-weight:750;margin-top:4px;overflow-wrap:anywhere}.note{font-size:11px;color:var(--muted);margin-top:5px}.columns{display:grid;grid-template-columns:1.1fr .9fr;gap:14px}.panel{margin-bottom:14px}.panel h2{font-size:16px;margin:0 0 12px}.stage{display:flex;justify-content:space-between;gap:12px;padding:10px 0;border-bottom:1px solid var(--line)}.state{font-size:10px;border-radius:20px;padding:4px 8px;white-space:nowrap}.ok{background:#123b31;color:var(--ok)}.warn{background:#49391f;color:var(--warn)}.bad{background:#492632;color:var(--bad)}.unknown{background:#293750;color:#c8d5e8}table{width:100%;border-collapse:collapse;font-size:12px}td,th{text-align:left;padding:9px 7px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}td:first-child{color:var(--muted);width:38%}ul{padding-left:20px}li{margin:7px 0;color:#d8e3f3}.hidden{display:none}.section{display:none}.section.active{display:block}.empty{color:var(--muted);padding:14px;border:1px dashed var(--line);border-radius:10px}.danger{color:var(--warn)}footer{font-size:11px;color:var(--muted);margin-top:22px}@media(max-width:850px){.columns{grid-template-columns:1fr}main{padding:18px 12px 40px}}
</style></head><body><main>
<header class="head"><div><h1>🎬 The Success Paradoxs</h1><div class="muted">YouTube Automation · Control Room V2</div></div><div><span class="pill">LOCAL · READ ONLY</span> <button class="refresh" onclick="refresh()">↻ Refresh</button></div></header>
<nav class="nav" id="nav"></nav>
<section id="overview" class="section active"><div class="grid" id="kpis"></div><div class="columns"><div class="panel"><h2>Pipeline status</h2><div id="pipeline"></div></div><div class="panel"><h2>Latest production run</h2><div id="latest"></div></div></div><div class="panel"><h2>Attention required</h2><ul id="alerts"></ul></div></section>
<section id="research" class="section"><div class="grid" id="research-kpis"></div><div class="panel"><h2>Research sources</h2><div id="research-details"></div></div></section>
<section id="scripts" class="section"><div class="panel"><h2>Scripts & QA evidence</h2><div id="scripts-details"></div></div></section>
<section id="voice" class="section"><div class="panel"><h2>Voiceover evidence</h2><div id="voice-details"></div></div></section>
<section id="visuals" class="section"><div class="panel"><h2>Visual asset evidence</h2><div id="visuals-details"></div></div></section>
<section id="render" class="section"><div class="panel"><h2>Rendering evidence</h2><div id="render-details"></div></div></section>
<section id="logs" class="section"><div class="panel"><h2>Recent run reports & logs</h2><div id="logs-details"></div></div></section>
<section id="publishing" class="section"><div class="panel"><h2>Publishing & authorization</h2><div id="publishing-details"></div><p class="danger">Dashboard does not upload or publish. Public upload requires separate explicit authorization in the production workflow.</p></div></section>
<section id="health" class="section"><div class="grid" id="health-kpis"></div><div class="panel"><h2>System health & data freshness</h2><div id="health-details"></div></div></section>
<footer id="foot">Read-only dashboard. Missing evidence is UNKNOWN, never treated as PASS. No generation, render, approval, or upload actions are exposed.</footer>
</main><script>
const tabs=[['overview','Overview'],['research','Research'],['scripts','Scripts & QA'],['voice','Voiceover'],['visuals','Visuals'],['render','Rendering'],['logs','Logs'],['publishing','Publishing'],['health','System Health']];
const esc=v=>String(v===null||v===undefined||v===''?'—':v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function table(obj){let entries=Object.entries(obj||{});return entries.length?`<table>${entries.map(([k,v])=>`<tr><td>${esc(k)}</td><td>${esc(typeof v==='object'?JSON.stringify(v):v)}</td></tr>`).join('')}</table>`:'<div class="empty">No matching evidence found.</div>'}
function badge(s){s=String(s??'UNKNOWN');let c=/PASS|COMPLETE|HEALTHY|PRESENT/i.test(s)?'ok':/FAIL|ERROR|MISSING/i.test(s)?'bad':/PENDING|BLOCK|HOLD|DISABLED|NOT_AUTH/i.test(s)?'warn':'unknown';return `<span class="state ${c}">${esc(s)}</span>`}
function card(k,v,n){return `<div class="card"><div class="k">${esc(k)}</div><div class="v">${esc(v)}</div><div class="note">${esc(n||'')}</div></div>`}
function list(items){return items?.length?items.map(x=>`<li>${esc(x)}</li>`).join(''):'<li>No recorded alerts. This does not prove end-to-end readiness.</li>'}
function renderData(d){const nav=document.getElementById('nav');nav.innerHTML=tabs.map(([id,label],i)=>`<button class="${i===0?'active':''}" data-tab="${id}">${label}</button>`).join('');nav.querySelectorAll('button').forEach(b=>b.onclick=()=>{document.querySelectorAll('.section').forEach(s=>s.classList.remove('active'));document.getElementById(b.dataset.tab).classList.add('active');nav.querySelectorAll('button').forEach(x=>x.classList.toggle('active',x===b))});
const k=d.overview;document.getElementById('kpis').innerHTML=[card('Research candidates',k.research_candidates,k.research_source),card('Approved research topics',k.approved_topics,k.approved_source),card('Latest run',k.latest_run_status,k.latest_run_file),card('Scripts found',k.scripts_count,'Files discovered'),card('Voiceover files',k.voice_files,'Files discovered'),card('Visual assets',k.visual_assets,'Files discovered'),card('Rendered videos',k.rendered_videos,'Files discovered'),card('Public upload',k.public_upload,'Never inferred from render')].join('');
document.getElementById('pipeline').innerHTML=d.pipeline.map(x=>`<div class="stage"><span>${esc(x.name)}</span>${badge(x.status)}</div>`).join('');document.getElementById('latest').innerHTML=table(d.latest_run);document.getElementById('alerts').innerHTML=list(d.alerts);
document.getElementById('research-kpis').innerHTML=[card('Candidates',d.research.candidates,d.research.ranking_status),card('Approved topics',d.research.approved_topics,d.research.approval_status),card('Research report',d.research.report_status,d.research.report_age)].join('');document.getElementById('research-details').innerHTML=table(d.research.details);
for(const [id,key] of [['scripts','scripts'],['voice','voice'],['visuals','visuals'],['render','rendering'],['logs','logs'],['publishing','publishing'],['health','health']]){let el=document.getElementById(id+'-details');if(el)el.innerHTML=table(d[key].details)}
document.getElementById('health-kpis').innerHTML=[card('Root directory',d.health.root_status,d.health.root),card('Read-only mode','ENABLED','GET endpoints only'),card('HTTP binding','127.0.0.1','Local machine only')].join('');document.getElementById('foot').textContent='Last refreshed '+d.generated_at+' · '+d.data_policy;
}
async function refresh(){try{let r=await fetch('/api/status',{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);renderData(await r.json())}catch(e){document.getElementById('kpis').innerHTML=card('Dashboard error',e.message,'Check root path and server logs')}}refresh();setInterval(refresh,30000);
</script></body></html>'''


def _json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
        return value if isinstance(value, dict) else {}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}


def _csv_rows(path: Path) -> list[dict[str, str]]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    except (OSError, UnicodeError, csv.Error):
        return []


def _latest(paths: list[Path]) -> Path | None:
    existing = [p for p in paths if p.is_file()]
    return max(existing, key=lambda p: p.stat().st_mtime_ns) if existing else None


def _relative(path: Path | None, root: Path) -> str:
    if path is None:
        return "NOT_FOUND"
    try:
        return str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return "OUTSIDE_PROJECT_ROOT"


def _files(root: Path, patterns: tuple[str, ...], suffixes: tuple[str, ...] = ()) -> list[Path]:
    found: list[Path] = []
    for pattern in patterns:
        try:
            found.extend(p for p in root.glob(pattern) if p.is_file())
        except OSError:
            continue
    if suffixes:
        found = [p for p in found if p.suffix.lower() in suffixes]
    unique = {str(p.resolve()): p for p in found}
    return sorted(unique.values(), key=lambda p: p.stat().st_mtime_ns, reverse=True)[:MAX_SCAN]


def _file_summary(paths: list[Path], root: Path) -> dict[str, Any]:
    return {"count": len(paths), "latest": _relative(paths[0], root) if paths else "NOT_FOUND",
            "examples": [_relative(p, root) for p in paths[:8]]}


def build_status(root: Path | str = ROOT) -> dict[str, Any]:
    root = Path(root).resolve()
    reports = root / "reports"
    research_dir = root / "data" / "research" / "youtube_universe_v33"
    ranking_path = research_dir / "latest_candidate_ranking_v33.csv"
    approved_path = research_dir / "latest_approved_topics_v33.csv"
    research_report_path = research_dir / "latest_master_dashboard_report_v33.json"
    ranking = _csv_rows(ranking_path)
    approved = _csv_rows(approved_path)
    research_report = _json(research_report_path)
    run_paths = _files(reports, ("phase2_runs/*/phase2_pipeline_report.json", "phase2_integrated_runs/*/phase2_integrated_report.json"))
    run_path = _latest(run_paths)
    run = _json(run_path) if run_path else {}
    script_files = _files(root, ("production/runs/**/*script*.txt", "production/runs/**/*script*.md", "production/runs/**/*draft*.txt", "production/runs/**/*draft*.md", "production/runs/**/*script*.json"), (".txt", ".md", ".json"))
    qa_files = _files(root, ("production/runs/**/*qa*.json", "reports/**/*qa*.json", "reports/**/*fact*check*.json"), (".json",))
    voice_files = _files(root, ("production/runs/**/*voice*", "production/runs/**/*audio*", "reports/voice_smoke_tests/**/*"))
    visual_files = _files(root, ("production/runs/**/*visual*", "production/runs/**/*asset*", "production/runs/**/*image*"))
    render_files = _files(root, ("production/runs/**/*render*", "production/runs/**/*final*.mp4", "production/runs/**/*video*.mp4", "reports/**/*render*.json"))
    log_files = _files(root, ("reports/phase2_runs/*/*.json", "reports/phase2_integrated_runs/*/*.json", "reports/voice_smoke_tests/**/*", "logs/**/*"))
    pub_files = _files(root, ("reports/**/*publish*.json", "reports/**/*upload*.json", "production/**/*publish*.json", "production/**/*upload*.json"), (".json",))
    stages = [
        ("Research data", ranking_path.exists()), ("Draft generator", (root/"production/draft_generator_v2.py").exists()),
        ("Fact-check engine", (root/"production/automated_fact_check_v2.py").exists()),
        ("Script QA engine", (root/"production/script_qa_v1.py").exists()),
        ("Voiceover engine", (root/"production/automated_voiceover_engine_v1.py").exists()),
        ("Visual engine", (root/"production/automated_visual_engine_v1.py").exists()),
        ("FFmpeg renderer", (root/"production/phase2_ffmpeg_renderer_v1.py").exists()),
    ]
    pipeline = [{"name": name, "status": "PRESENT · VALIDATION NOT IMPLIED" if ok else "MISSING"} for name, ok in stages]
    stage_results = {str(x.get("stage")): str(x.get("status")) for x in run.get("stages", []) if isinstance(x, dict)}
    for item in pipeline:
        match = next((v for k, v in stage_results.items() if item["name"].split()[0].lower() in k.lower()), None)
        if match:
            item["status"] = match
    approved_flag = bool(run.get("production_approved", False))
    render_auth = bool(run.get("render_authorized", False))
    public_auth = bool(run.get("public_upload_authorization", False) or run.get("upload_authorized", False))
    actual_render = any(p.suffix.lower() in {".mp4", ".mkv", ".mov", ".webm"} for p in render_files)
    alerts: list[str] = []
    if not ranking_path.exists(): alerts.append("Canonical research ranking CSV is missing.")
    if not run_path: alerts.append("No readable Phase 2 production report found; run completion is UNKNOWN.")
    if not qa_files: alerts.append("No QA/fact-check report files discovered by dashboard scan.")
    if not voice_files: alerts.append("No voiceover/audio artifacts discovered by dashboard scan.")
    if not visual_files: alerts.append("No visual asset artifacts discovered by dashboard scan.")
    if not actual_render: alerts.append("No rendered video file discovered; render completion is not proven.")
    if not public_auth: alerts.append("Public upload authorization is not present in the latest run evidence.")
    if run.get("status") not in ("PASS", "SUCCESS", "COMPLETED"):
        alerts.append("Latest run status is not a confirmed PASS/SUCCESS/COMPLETED state.")
    generated = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    research_mtime = datetime.fromtimestamp(research_report_path.stat().st_mtime, timezone.utc).astimezone().isoformat(timespec="seconds") if research_report_path.exists() else "UNKNOWN"
    latest = {"report": _relative(run_path, root), "status": run.get("status", "UNKNOWN"), "topic_id": run.get("topic_id", "UNKNOWN"),
              "started_at": run.get("started_at", "UNKNOWN"), "draft_directory": run.get("draft_directory", "UNKNOWN"),
              "production_approved": approved_flag, "render_authorized": render_auth, "public_upload_authorized": public_auth,
              "render_artifact_found": actual_render}
    return {
      "generated_at": generated,
      "data_policy": "Read-only discovery · missing evidence remains UNKNOWN · authorization is not inferred",
      "overview": {"research_candidates": len(ranking) if ranking_path.exists() else "UNKNOWN", "research_source": _relative(ranking_path, root),
        "approved_topics": len(approved) if approved_path.exists() else "UNKNOWN", "approved_source": _relative(approved_path, root),
        "latest_run_status": run.get("status", "UNKNOWN"), "latest_run_file": _relative(run_path, root),
        "scripts_count": len(script_files), "voice_files": len(voice_files), "visual_assets": len(visual_files),
        "rendered_videos": sum(p.suffix.lower() in {".mp4", ".mkv", ".mov", ".webm"} for p in render_files),
        "public_upload": "AUTHORIZED" if public_auth else "NOT AUTHORIZED"},
      "pipeline": pipeline, "latest_run": latest, "alerts": alerts,
      "research": {"candidates": len(ranking) if ranking_path.exists() else "UNKNOWN", "ranking_status": "FOUND" if ranking_path.exists() else "MISSING",
        "approved_topics": len(approved) if approved_path.exists() else "UNKNOWN", "approval_status": "SOURCE FILE FOUND" if approved_path.exists() else "NO APPROVAL EVIDENCE",
        "report_status": "FOUND" if research_report_path.exists() else "MISSING", "report_age": research_mtime,
        "details": {"ranking_csv": _relative(ranking_path, root), "approved_topics_csv": _relative(approved_path, root),
          "master_report_json": _relative(research_report_path, root), "report_generated_at": research_report.get("generated_at", "UNKNOWN"),
          "report_kpis": research_report.get("kpis", {}), "report_freshness": research_mtime}},
      "scripts": {"details": {"script_files_found": len(script_files), "script_examples": [_relative(p, root) for p in script_files[:12]],
        "qa_reports_found": len(qa_files), "qa_examples": [_relative(p, root) for p in qa_files[:12]], "latest_run_script_gate": run.get("script_gate", run.get("script_qa_status", "UNKNOWN"))}},
      "voice": {"details": {"voiceover_files_found": len(voice_files), **_file_summary(voice_files, root),
        "voiceover_engine_present": (root/"production/automated_voiceover_engine_v1.py").exists(), "latest_run_voice_stage": stage_results.get("voiceover", "UNKNOWN")}},
      "visuals": {"details": {"visual_files_found": len(visual_files), **_file_summary(visual_files, root),
        "visual_engine_present": (root/"production/automated_visual_engine_v1.py").exists(), "latest_run_visual_stage": stage_results.get("visual", "UNKNOWN")}},
      "rendering": {"details": {"render_artifacts_found": sum(p.suffix.lower() in {".mp4", ".mkv", ".mov", ".webm"} for p in render_files),
        "render_related_files_found": len(render_files), "render_examples": [_relative(p, root) for p in render_files[:12]],
        "render_authorized": render_auth, "actual_render_file_found": actual_render, "latest_run_render_stage": stage_results.get("render", "UNKNOWN")}},
      "logs": {"details": {"report_and_log_files_found": len(log_files), "latest_report_or_log": _relative(log_files[0], root) if log_files else "NOT_FOUND",
        "recent_examples": [_relative(p, root) for p in log_files[:20]], "latest_run_report": _relative(run_path, root)}},
      "publishing": {"details": {"publishing_records_found": len(pub_files), "publishing_examples": [_relative(p, root) for p in pub_files[:12]],
        "production_approved": approved_flag, "render_authorized": render_auth, "upload_authorized_in_latest_run": bool(run.get("upload_authorized", False)),
        "public_upload_authorization": public_auth, "dashboard_can_publish": False}},
      "health": {"root": str(root), "root_status": "FOUND" if root.is_dir() else "MISSING",
        "details": {"project_root_exists": root.is_dir(), "reports_directory_exists": reports.is_dir(), "research_directory_exists": research_dir.is_dir(),
          "production_directory_exists": (root/"production").is_dir(), "dashboard_host": HOST, "dashboard_port": PORT,
          "scan_limit_per_category": MAX_SCAN, "latest_report_mtime": _relative(run_path, root)}}
    }


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        route = urlparse(self.path).path
        if route == "/":
            body, content_type = HTML.encode("utf-8"), "text/html; charset=utf-8"
        elif route == "/api/status":
            body, content_type = json.dumps(build_status(), ensure_ascii=False, indent=2).encode("utf-8"), "application/json; charset=utf-8"
        elif route == "/health":
            body, content_type = b'{"status":"healthy","mode":"read-only"}', "application/json; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self' 'unsafe-inline'; connect-src 'self'; object-src 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        self.send_error(405, "Read-only dashboard")

    def log_message(self, fmt: str, *args: Any) -> None:
        print("%s - %s" % (self.address_string(), fmt % args))


def main() -> None:
    if not (ROOT / "config" / "channel.yaml").is_file():
        raise SystemExit(f"Project config not found under {ROOT}. Set YOUTUBE_AUTOMATION_ROOT to repository path.")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"YouTube Automation Control Room V2: http://{HOST}:{PORT}")
    print("READ-ONLY · loopback only · no approval, render, or upload actions")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard…")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
