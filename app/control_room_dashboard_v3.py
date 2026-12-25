from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

try:
    from .control_room_dashboard_v2 import ROOT, HOST, build_status, HTML as BASE_HTML
    from .research_dashboard_v1 import build_research_status
except ImportError:
    from control_room_dashboard_v2 import ROOT, HOST, build_status, HTML as BASE_HTML
    from research_dashboard_v1 import build_research_status

PORT = int(os.environ.get("YOUTUBE_DASHBOARD_PORT", "8767"))

OLD_SECTION = '<section id="research" class="section"><div class="grid" id="research-kpis"></div><div class="panel"><h2>Research sources</h2><div id="research-details"></div></div></section>'

NEW_SECTION = """
<section id="research" class="section">
  <div class="grid" id="research-kpis"></div>
  <div class="panel">
    <h2>Approval pipeline reconciliation</h2>
    <p class="muted">Each approval stage is independent. Research approval does not mean production approval.</p>
    <div id="research-counts"></div>
  </div>
  <div class="panel">
    <h2>Candidate-level evidence</h2>
    <input id="research-filter" type="search" placeholder="Search by video ID or title" style="width:100%;padding:11px;margin:0 0 12px;background:#0a1020;color:#eef4ff;border:1px solid #36547c;border-radius:8px">
    <div id="research-table" style="overflow-x:auto"></div>
  </div>
  <div class="panel"><h2>Data integrity</h2><div id="research-integrity"></div></div>
  <div class="panel"><h2>Source files and freshness</h2><div id="research-sources"></div></div>
</section>
"""

OLD_RENDER = "document.getElementById('research-kpis').innerHTML=[card('Candidates',d.research.candidates,d.research.ranking_status),card('Approved topics',d.research.approved_topics,d.research.approval_status),card('Research report',d.research.report_status,d.research.report_age)].join('');document.getElementById('research-details').innerHTML=table(d.research.details);"

NEW_RENDER = """
renderResearch(d.research_intelligence);
"""

RESEARCH_JS = r"""
function researchTable(rows){
  if(!rows?.length) return '<div class="empty">No candidate records available.</div>';
  const cols=[
    ['video_id','Video ID'],['title','Title'],['ranking_status','Ranking'],
    ['human_decision','Human review'],['topic_decision','Topic decision'],
    ['research_gate','Research gate'],['research_decision','Research approval'],
    ['package_status','Package'],['production_approval','Production approval']
  ];
  return `<table><thead><tr>${cols.map(c=>`<th>${esc(c[1])}</th>`).join('')}</tr></thead><tbody>${
    rows.map(row=>`<tr>${cols.map(c=>`<td>${esc(row[c[0]])}</td>`).join('')}</tr>`).join('')
  }</tbody></table>`;
}
function renderResearch(r){
  if(!r){document.getElementById('research-table').innerHTML='<div class="empty">Research data unavailable.</div>';return;}
  document.getElementById('research-kpis').innerHTML=[
    card('Candidate records',r.candidate_count,r.reconciliation_count+' reconciled'),
    card('Approved topic file rows',r.approved_topic_file_rows,'Source file row count; not production approval'),
    card('Research report freshness',r.report.freshness,r.report.age_days===null?'Age unknown':r.report.age_days+' days old')
  ].join('');
  const c=r.counts;
  const groups=[
    ['Human review',c.human_decisions],
    ['Topic decision',c.topic_decisions],
    ['Research gate',c.research_gates],
    ['Research approval',c.research_decisions],
    ['Package status',c.package_statuses],
    ['Production approval',c.production_approvals],
    ['Content quality',c.content_quality]
  ];
  document.getElementById('research-counts').innerHTML=groups.map(([name,values])=>
    `<div class="stage"><strong>${esc(name)}</strong><span>${esc(JSON.stringify(values))}</span></div>`
  ).join('');
  const tableEl=document.getElementById('research-table');
  const filter=document.getElementById('research-filter');
  const draw=()=>{
    const q=(filter.value||'').toLowerCase();
    const rows=r.reconciliation.filter(x=>
      String(x.video_id+' '+x.title).toLowerCase().includes(q)
    );
    tableEl.innerHTML=`<div class="note">${rows.length} of ${r.reconciliation.length} candidates</div>`+researchTable(rows);
  };
  filter.oninput=draw;
  draw();
  document.getElementById('research-integrity').innerHTML=table({
    duplicate_ids:r.integrity.duplicate_ids,
    missing_linked_records:r.integrity.missing_linked_records,
    orphan_research_decision_ids:r.integrity.orphan_research_decision_ids,
    ranking_ids_without_unique_record:r.integrity.ranking_ids_without_unique_record
  });
  document.getElementById('research-sources').innerHTML=table(r.sources);
}
"""

def build_dashboard_status(root: Path | str = ROOT) -> dict:
    root = Path(root).resolve()
    result = build_status(root)
    result["research_intelligence"] = build_research_status(root)
    result["dashboard_version"] = "V3"
    result["dashboard_mode"] = "READ_ONLY"
    return result


def build_html() -> str:
    html = BASE_HTML
    if OLD_SECTION not in html:
        raise RuntimeError("V2 research section anchor not found; refusing unsafe integration.")
    if OLD_RENDER not in html:
        raise RuntimeError("V2 research renderer anchor not found; refusing unsafe integration.")

    html = html.replace(OLD_SECTION, NEW_SECTION, 1)
    html = html.replace(OLD_RENDER, NEW_RENDER, 1)
    html = html.replace(
        "function renderData(d){",
        RESEARCH_JS + "\nfunction renderData(d){",
        1
    )
    html = html.replace("Control Room V2", "Control Room V3", 1)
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
                build_dashboard_status(), ensure_ascii=False, indent=2
            ).encode("utf-8")
            content_type = "application/json; charset=utf-8"
        elif route == "/health":
            body = b'{"status":"healthy","mode":"read-only","version":"V3"}'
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
    print(f"YouTube Automation Control Room V3: http://{HOST}:{PORT}")
    print("READ-ONLY | no approval, generation, rendering, or upload actions")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()