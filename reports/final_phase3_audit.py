import json, sqlite3, subprocess, re
from pathlib import Path
from collections import Counter

ROOT = Path(".")
OUT = ROOT / "reports" / "FINAL_PHASE3_AUDIT.txt"
lines = []

def p(*x):
    lines.append(" ".join(map(str, x)))

p("========== FINAL PHASE 3 CONSOLIDATED AUDIT ==========")

# 1. Git
p("\n--- GIT ---")
for args in (["branch", "--show-current"], ["log", "-1", "--oneline"], ["status", "--short"]):
    r = subprocess.run(["git", *args], capture_output=True, text=True)
    p("$ git", *args)
    p(r.stdout.strip() or "(no output)")
    if r.stderr.strip(): p("STDERR:", r.stderr.strip())

# 2. Config
p("\n--- CHANNEL CONFIG ---")
cfg = ROOT / "config" / "channel.yaml"
if cfg.exists():
    try:
        import yaml
        data = yaml.safe_load(cfg.read_text(encoding="utf-8-sig")) or {}
        p(json.dumps(data, indent=2, ensure_ascii=False))
    except Exception as e:
        p("CONFIG READ ERROR:", repr(e))
else:
    p("channel.yaml missing")

# 3. USA database schema and compact statistics
p("\n--- USA DATABASE ---")
db = ROOT / "data/research/youtube_universe_v35_us/youtube_universe.db"
if db.exists():
    con = sqlite3.connect(f"file:{db.resolve().as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    for row in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
        name = row["name"]
        safe = '"' + name.replace('"', '""') + '"'
        cols = [x["name"] for x in con.execute(f"PRAGMA table_info({safe})")]
        count = con.execute(f"SELECT COUNT(*) FROM {safe}").fetchone()[0]
        p(f"\nTABLE {name}: {count} rows")
        p("COLUMNS:", ", ".join(cols))
        if name == "videos" and count:
            for col in ("languages", "relevance_status", "category_matches"):
                if col in cols:
                    vals = con.execute(
                        f"SELECT {col}, COUNT(*) n FROM {safe} GROUP BY {col} ORDER BY n DESC LIMIT 12"
                    ).fetchall()
                    p(col, [tuple(v) for v in vals])
            if "title" in cols:
                rows = con.execute(
                    f"SELECT video_id,title,languages,relevance_score,relevance_status "
                    f"FROM {safe} ORDER BY relevance_score DESC LIMIT 12"
                ).fetchall()
                for x in rows: p("TOP VIDEO:", dict(x))
    con.close()
else:
    p("USA database missing")

# 4. Latest research report
p("\n--- LATEST USA RESEARCH REPORT ---")
reports = sorted(db.parent.glob("latest_universe_report*.json"))
if reports:
    f = reports[-1]
    try:
        d = json.loads(f.read_text(encoding="utf-8-sig"))
        p("FILE:", f, "GENERATED:", d.get("generated_at"))
        for k in ("search_calls_this_run","detail_calls_this_run","search_jobs_planned",
                  "raw_search_results_this_run","unique_discovered_total",
                  "new_video_details_saved_this_run","master_database_total",
                  "relevance_summary","duration_analysis","category_analysis",
                  "stop_reason","limitations"):
            if k in d: p(k + ":", json.dumps(d[k], ensure_ascii=False)[:2500])
        for k in ("top_documentary_candidates","top_shorts_candidates"):
            arr = d.get(k, [])
            p(k, "count=", len(arr) if isinstance(arr, list) else "n/a")
            if isinstance(arr, list):
                for x in arr[:5]: p("CANDIDATE:", json.dumps(x, ensure_ascii=False)[:700])
    except Exception as e:
        p("REPORT ERROR:", repr(e))
else:
    p("No latest report found")

# 5. Research workspace inventory, compact
p("\n--- RESEARCH WORKSPACES ---")
for base in (ROOT/"data/research", ROOT/"research_workspace_v35_us", ROOT/"production/runs"):
    if base.exists():
        p("DIRECTORY:", base)
        found = list(base.rglob("*"))
        files = [x for x in found if x.is_file()]
        p("FILE COUNT:", len(files))
        for x in files:
            if any(t in str(x).lower() for t in ("claim","evidence","source","research","brief","script")):
                p("RELEVANT FILE:", x, x.stat().st_size, "bytes")

# 6. Production code: hardcoded references, language, entrypoints, gate behavior
p("\n--- PRODUCTION CODE AUDIT ---")
markers = (
    "E1irX9cDX8U", "youtube_universe_v33", "research_workspace_v33",
    "Roman Hinglish", "Hindi", "en-US", "argparse",
    "production_approved", "render_authorized", "upload_authorized",
    "HOLD_NO_CROSS_TOPIC_COMPARISON", "SCRIPT_CORPUS_INSUFFICIENT"
)
prod = ROOT/"production"
for f in sorted(prod.glob("*.py")):
    try:
        text = f.read_text(encoding="utf-8-sig")
    except Exception:
        continue
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        if any(m.lower() in line.lower() for m in markers):
            hits.append((n, line.strip()[:240]))
    if hits:
        p("\nFILE:", f)
        for n, line in hits[:35]: p(f"L{n}:", line)
        if len(hits) > 35: p("... additional matches:", len(hits)-35)

# 7. Approval/production state files
p("\n--- APPROVAL / MANIFEST STATE ---")
for base in (ROOT/"production/runs", ROOT/"data"):
    if base.exists():
        for f in base.rglob("*"):
            if f.is_file() and f.name.lower() in ("manifest.json","approval.json","production_state.json"):
                try:
                    d = json.loads(f.read_text(encoding="utf-8-sig"))
                    selected = {k:v for k,v in d.items() if any(
                        w in k.lower() for w in ("approv","authoriz","render","upload","status","topic")
                    )} if isinstance(d,dict) else str(d)[:500]
                    p("STATE:", f, json.dumps(selected, ensure_ascii=False)[:1000])
                except Exception as e:
                    p("STATE READ ERROR:", f, repr(e))

# 8. Tests
p("\n--- COMPLETE TEST SUITE ---")
py = ROOT/".venv/Scripts/python.exe"
if py.exists():
    r = subprocess.run([str(py), "-m", "pytest", "-q", "--import-mode=importlib", "tests"],
                       capture_output=True, text=True)
    p("EXIT CODE:", r.returncode)
    p(r.stdout.strip())
    if r.stderr.strip(): p("STDERR:", r.stderr.strip())
else:
    p("Project virtual environment missing")

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
print("\nAUDIT REPORT SAVED:", OUT.resolve())
