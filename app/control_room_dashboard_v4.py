from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

try:
    from .control_room_dashboard_v3 import (
        ROOT, HOST, build_dashboard_status, HTML as V3_HTML
    )
    from .scripts_qa_dashboard_v1 import build_scripts_qa_status
    from .voiceover_intelligence_v1 import build_voiceover_status
    from .visuals_intelligence_v1 import build_visuals_status
except ImportError:
    from control_room_dashboard_v3 import (
        ROOT, HOST, build_dashboard_status, HTML as V3_HTML
    )
    from scripts_qa_dashboard_v1 import build_scripts_qa_status
    from voiceover_intelligence_v1 import build_voiceover_status
    from visuals_intelligence_v1 import build_visuals_status

PORT = 8768

OLD_SECTION = '<section id="scripts" class="section"><div class="panel"><h2>Scripts & QA evidence</h2><div id="scripts-details"></div></div></section>'

NEW_SECTION = """
<section id="scripts" class="section">
  <div class="grid" id="scripts-kpis"></div>
  <div class="panel"><h2>Script gate evidence</h2><div id="scripts-gates"></div></div>
  <div class="panel">
    <h2>Script inventory</h2>
    <input id="script-filter" type="search" placeholder="Search script, run ID or status" style="width:100%;padding:11px;margin-bottom:12px;background:#0a1020;color:#eef4ff;border:1px solid #36547c;border-radius:8px">
    <div id="scripts-table" style="overflow-x:auto"></div>
  </div>
  <div class="panel"><h2>QA and fact-check reports</h2><div id="qa-table" style="overflow-x:auto"></div></div>
  <div class="panel"><h2>Evidence policy</h2><p id="scripts-policy" class="muted"></p></div>
</section>
"""

OLD_RENDER = "for(const [id,key] of [['scripts','scripts'],['voice','voice'],['visuals','visuals'],['render','rendering'],['logs','logs'],['publishing','publishing'],['health','health']]){let el=document.getElementById(id+'-details');if(el)el.innerHTML=table(d[key].details)}"

NEW_RENDER = """
renderScripts(d.scripts_intelligence);
renderVoice(d.voice_intelligence);
renderVisuals(d.visual_intelligence);
renderRender(d.render_intelligence);
for(const [id,key] of [['voice','voice'],['render','rendering'],['logs','logs'],['publishing','publishing'],['health','health']]){let el=document.getElementById(id+'-details');if(el)el.innerHTML=table(d[key].details)}
"""

SCRIPT_JS = r"""
function renderScripts(s){
  if(!s)return;
  document.getElementById('scripts-kpis').innerHTML=[
    card('Script files',s.script_count,'Discovered source files'),
    card('QA reports',s.qa_report_count,'Discovered JSON reports'),
    card('Scripts with linked QA',s.scripts_with_linked_qa,'Matched by run directory'),
    card('Scripts without linked QA',s.scripts_without_linked_qa,'Missing or unlinked evidence')
  ].join('');
  document.getElementById('scripts-gates').innerHTML=table({
    script_gate_counts:s.script_gate_counts,
    fact_check_gate_counts:s.fact_check_gate_counts
  });
  const scriptRows=s.scripts||[];
  const filter=document.getElementById('script-filter');
  const draw=()=>{
    const q=(filter.value||'').toLowerCase();
    const rows=scriptRows.filter(x=>
      JSON.stringify(x).toLowerCase().includes(q)
    );
    document.getElementById('scripts-table').innerHTML=
      `<div class="note">${rows.length} of ${scriptRows.length} scripts</div>`+
      (rows.length?`<table><thead><tr><th>File</th><th>Run ID</th><th>QA evidence</th><th>Script gate</th><th>Fact-check gate</th><th>Size</th></tr></thead><tbody>${
        rows.map(x=>`<tr><td>${esc(x.file)}</td><td>${esc(x.run_id)}</td><td>${esc(x.qa_evidence)}</td><td>${esc(x.script_gate)}</td><td>${esc(x.fact_check_gate)}</td><td>${esc(x.size_bytes)}</td></tr>`).join('')
      }</tbody></table>`:'<div class="empty">No matching scripts.</div>');
  };
  filter.oninput=draw;
  draw();
  const reports=s.qa_reports||[];
  document.getElementById('qa-table').innerHTML=reports.length?
    `<table><thead><tr><th>Report</th><th>Run ID</th><th>Readable</th><th>Overall status</th><th>Script gate</th><th>Fact-check gate</th></tr></thead><tbody>${
      reports.map(x=>`<tr><td>${esc(x.file)}</td><td>${esc(x.run_id)}</td><td>${esc(x.report_readability)}</td><td>${esc(x.overall_status)}</td><td>${esc(x.script_gate)}</td><td>${esc(x.fact_check_gate)}</td></tr>`).join('')
    }</tbody></table>`:'<div class="empty">No QA/fact-check reports discovered.</div>';
  document.getElementById('scripts-policy').textContent=s.policy;
}
"""

VOICE_SECTION = '\n<section id="voice" class="section">\n  <div class="grid" id="voice-kpis"></div>\n  <div class="panel"><h2>Voiceover inventory</h2><div id="voice-table" style="overflow-x:auto"></div></div>\n  <div class="panel"><h2>Voiceover reports</h2><div id="voice-reports" style="overflow-x:auto"></div></div>\n  <div class="panel"><h2>Voiceover evidence policy</h2><p id="voice-policy" class="muted"></p></div>\n</section>\n'

VOICE_JS = '\nfunction renderVoice(v){\n  if(!v)return;\n  document.getElementById(\'voice-kpis\').innerHTML=[\n    card(\'Audio files\',v.audio_count,\'Discovered audio artifacts\'),\n    card(\'Voice reports\',v.report_count,\'Discovered JSON reports\'),\n    card(\'Audio with reports\',v.audio_with_reports,\'Matched by run ID\'),\n    card(\'Audio without reports\',v.audio_without_reports,\'Evidence not linked\')\n  ].join(\'\');\n\n  const audio=v.audio||[];\n  document.getElementById(\'voice-table\').innerHTML=audio.length?\n    `<table><thead><tr><th>Audio file</th><th>Run ID</th><th>Evidence</th><th>Stage status</th><th>Size bytes</th></tr></thead><tbody>${\n      audio.map(x=>`<tr><td>${esc(x.file)}</td><td>${esc(x.run_id)}</td><td>${esc(x.evidence_status)}</td><td>${esc(x.voice_stage_status)}</td><td>${esc(x.size_bytes)}</td></tr>`).join(\'\')\n    }</tbody></table>`:\'<div class="empty">No audio artifacts discovered.</div>\';\n\n  const reports=v.reports||[];\n  document.getElementById(\'voice-reports\').innerHTML=reports.length?\n    `<table><thead><tr><th>Report</th><th>Run ID</th><th>Readability</th><th>Status</th></tr></thead><tbody>${\n      reports.map(x=>`<tr><td>${esc(x.file)}</td><td>${esc(x.run_id)}</td><td>${esc(x.readability)}</td><td>${esc(x.status)}</td></tr>`).join(\'\')\n    }</tbody></table>`:\'<div class="empty">No voiceover reports discovered.</div>\';\n\n  document.getElementById(\'voice-policy\').textContent=v.policy;\n}\n'

VISUAL_SECTION = '\n<section id="visuals" class="section">\n  <div class="grid" id="visual-kpis"></div>\n  <div class="panel"><h2>Visual gate and file integrity</h2><div id="visual-gates"></div></div>\n  <div class="panel"><h2>Visual asset inventory</h2><div id="visual-assets" style="overflow-x:auto"></div></div>\n  <div class="panel"><h2>Visual packages and authorization</h2><div id="visual-packages" style="overflow-x:auto"></div></div>\n  <div class="panel"><h2>Visual evidence reports</h2><div id="visual-reports" style="overflow-x:auto"></div></div>\n  <div class="panel"><h2>Evidence policy</h2><p id="visual-policy" class="muted"></p></div>\n</section>\n'

VISUAL_JS = '\nfunction renderVisuals(v){\n  if(!v)return;\n  document.getElementById(\'visual-kpis\').innerHTML=[\n    card(\'Visual packages\',v.package_count,\'Manifest inventory\'),\n    card(\'Visual assets\',v.asset_count,\'Individual asset records\'),\n    card(\'Hash verified\',v.verified_assets,\'File integrity verified\'),\n    card(\'Unverified\',v.unverified_assets,\'Missing or incomplete evidence\')\n  ].join(\'\');\n\n  document.getElementById(\'visual-gates\').innerHTML=table({\n    package_gate_counts:v.gate_counts,\n    asset_integrity_counts:v.integrity_counts,\n    category_counts:v.category_counts\n  });\n\n  const assets=(v.packages||[]).flatMap(p=>(p.assets||[]).map(a=>({...a,package:p.manifest})));\n  document.getElementById(\'visual-assets\').innerHTML=assets.length?\n    `<table><thead><tr><th>Asset</th><th>Category</th><th>File integrity</th><th>Technical status</th><th>Provenance</th><th>Bytes</th></tr></thead><tbody>${\n      assets.map(a=>`<tr><td>${esc(a.asset_id)}</td><td>${esc(a.category)}</td><td>${esc(a.file_integrity)}</td><td>${esc(a.asset_status)}</td><td>${esc(a.provenance)}</td><td>${esc(a.size_bytes)}</td></tr>`).join(\'\')\n    }</tbody></table>`:\'<div class="empty">No visual assets discovered.</div>\';\n\n  const packages=v.packages||[];\n  document.getElementById(\'visual-packages\').innerHTML=packages.length?\n    `<table><thead><tr><th>Manifest</th><th>Gate</th><th>Assets</th><th>External media</th><th>Production</th><th>Render</th><th>Upload</th></tr></thead><tbody>${\n      packages.map(p=>`<tr><td>${esc(p.manifest)}</td><td>${esc(p.gate)}</td><td>${esc(p.asset_count)}</td><td>${esc(p.external_media_used)}</td><td>${esc(p.authorization.production_approved)}</td><td>${esc(p.authorization.render_authorized)}</td><td>${esc(p.authorization.upload_authorized)}</td></tr>`).join(\'\')\n    }</tbody></table>`:\'<div class="empty">No visual packages discovered.</div>\';\n\n  const reports=v.reports||[];\n  document.getElementById(\'visual-reports\').innerHTML=reports.length?\n    `<table><thead><tr><th>Report</th><th>Readability</th><th>Gate</th><th>Manifest linked</th></tr></thead><tbody>${\n      reports.map(r=>`<tr><td>${esc(r.file)}</td><td>${esc(r.readability)}</td><td>${esc(r.status)}</td><td>${esc(r.manifest_linked)}</td></tr>`).join(\'\')\n    }</tbody></table>`:\'<div class="empty">No visual reports discovered.</div>\';\n\n  document.getElementById(\'visual-policy\').textContent=v.policy;\n}\n'

RENDER_SECTION = r'''
<div class="panel" id="render-intelligence">
<h2>Render Intelligence V1</h2>
<div class="grid" id="render-kpis"></div>
<div class="panel"><h3>Render gate counts</h3><div id="render-gates"></div></div>
<div class="panel"><h3>Render jobs inventory</h3><div id="render-jobs" style="overflow-x:auto"></div></div>
<div class="panel"><h3>FFmpeg / FFprobe health</h3><div id="render-toolchain"></div></div>
<div class="panel"><h3>Separate authorization status</h3><div id="render-authorization"></div></div>
<p id="render-policy" class="muted"></p>
</div>
'''

RENDER_JS = r'''
function renderRender(s){
 if(!s)return;
 const counts=s.gate_counts||{};
 const jobs=s.jobs||[];
 const details=s.details||[];
 document.getElementById('render-kpis').innerHTML=[
  card('Render jobs',s.job_count,'Discovered video artifacts'),
  card('Gate PASS',counts.PASS||0,'Technical verification passed'),
  card('Gate HOLD',counts.HOLD||0,'Needs further evidence'),
  card('Gate FAIL',counts.FAIL||0,'Technical verification failed')
 ].join('');
 document.getElementById('render-gates').innerHTML=table({
  PASS:counts.PASS||0,HOLD:counts.HOLD||0,FAIL:counts.FAIL||0
 });
 const columns=jobs.length?Object.keys(jobs[0]):[];
 const val=v=>v==null?'':typeof v==='object'?JSON.stringify(v):String(v);
 document.getElementById('render-jobs').innerHTML=jobs.length?
  `<table><thead><tr>${columns.map(k=>`<th>${esc(k)}</th>`).join('')}</tr></thead><tbody>${
   jobs.map(j=>`<tr>${columns.map(k=>`<td>${esc(val(j[k]))}</td>`).join('')}</tr>`).join('')
  }</tbody></table>`:
  '<div class="empty">No render jobs discovered in configured scan locations.</div>';
 const tools=details.filter(x=>/ffmpeg|ffprobe/i.test(String(x.check||'')));
 document.getElementById('render-toolchain').innerHTML=tools.length?
  `<table><thead><tr><th>Component</th><th>Status / Version</th></tr></thead><tbody>${
   tools.map(x=>`<tr><td>${esc(x.check)}</td><td>${esc(x.status)}</td></tr>`).join('')
  }</tbody></table>`:'<div class="empty">Toolchain details unavailable.</div>';
 const auth=details.filter(x=>/authorization/i.test(String(x.check||'')));
 document.getElementById('render-authorization').innerHTML=auth.length?
  `<table><thead><tr><th>Authorization type</th><th>Policy</th></tr></thead><tbody>${
   auth.map(x=>`<tr><td>${esc(x.check)}</td><td>${esc(x.status)}</td></tr>`).join('')
  }</tbody></table>`:'<div class="empty">Authorization evidence unavailable.</div>';
 document.getElementById('render-policy').textContent=s.policy||'';
}
'''

from app.render_intelligence_v1 import build_render_intelligence_status

def build_v4_status(root: Path | str = ROOT) -> dict:
    result = build_dashboard_status(root)
    result["scripts_intelligence"] = build_scripts_qa_status(root)
    result["voice_intelligence"] = build_voiceover_status(root)
    result["visual_intelligence"] = build_visuals_status(root)
    result["render_intelligence"] = build_render_intelligence_status(root)
    result["dashboard_version"] = "V4"
    return result


def build_html() -> str:
    html = V3_HTML
    html, voice_count = re.subn(
        r"""(?s)<section\b(?=[^>]*\bid=["']voice["'])[^>]*>.*?</section>""",
        VOICE_SECTION,
        html,
        count=1,
    )
    if voice_count != 1:
        raise RuntimeError(
            "Expected exactly one inherited V3 Voiceover section; found "
            + str(voice_count) + ". Refusing unsafe HTML integration."
        )
    html, visual_count = re.subn(
        r'(?s)<section\b(?=[^>]*\bid="visuals")[^>]*>.*?</section>',
        VISUAL_SECTION,
        html,
        count=1,
    )
    if visual_count != 1:
        raise RuntimeError(
            "Expected exactly one inherited V3 Visuals section; found "
            + str(visual_count)
        )
    if OLD_SECTION not in html:
        raise RuntimeError("V3 scripts section anchor not found; refusing unsafe integration.")
    if OLD_RENDER not in html:
        raise RuntimeError("V3 scripts renderer anchor not found; refusing unsafe integration.")

    html = html.replace(OLD_SECTION, NEW_SECTION, 1)
    if VISUAL_SECTION not in html:
        raise RuntimeError("Visual section missing.")
    html = html.replace(
        VISUAL_SECTION,
        VISUAL_SECTION.replace("</section>", RENDER_SECTION + "\\n</section>"),
        1
    )
    html = html.replace(OLD_RENDER, NEW_RENDER, 1)
    html = html.replace(
        "function renderData(d){",
        SCRIPT_JS + "\n" + VOICE_JS + "\n" + VISUAL_JS + "\n" + RENDER_JS + "\nfunction renderData(d){",
        1
    )
    html = html.replace("Control Room V3", "Control Room V4", 1)
    return html


HTML = build_html()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        route = urlparse(self.path).path
        if route == "/":
            body = HTML.encode("utf-8")
            content_type = "text/html; charset=utf-8"
        elif route == "/api/status":
            body = json.dumps(
                build_v4_status(), ensure_ascii=False, indent=2
            ).encode("utf-8")
            content_type = "application/json; charset=utf-8"
        elif route == "/health":
            body = b'{"status":"healthy","mode":"read-only","version":"V4"}'
            content_type = "application/json; charset=utf-8"
        else:
            self.send_error(404)
            return

        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self' 'unsafe-inline'; connect-src 'self'; object-src 'none'; base-uri 'none'"
        )
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        self.send_error(405, "Read-only dashboard")


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"YouTube Automation Control Room V4: http://{HOST}:{PORT}")
    print("READ-ONLY | no generation, approval, rendering, or upload actions")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()